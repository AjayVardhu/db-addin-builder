// One call for the most common Revit tool: many items, one new value each. RenameCommand.cs shows it.
// Job does the rest: tick list, window with inputs and live preview, borrowing in workshared models,
// progress with Cancel, one Undo step, Revit's warnings, and a result with the skipped items.
using System;
using System.Collections.Generic;
using System.Linq;
using Autodesk.Revit.DB;
using Autodesk.Revit.UI;

namespace DbStarter
{
    /// <summary>T is Element (or a class of it), or a class of your own when Write creates something.</summary>
    public class Job<T> where T : class
    {
        public Job(string title, IEnumerable<T> items) { Title = title; Items = items.ToList(); }

        public string Title { get; private set; }
        public IList<T> Items { get; private set; }

        /// <summary>One entry per item it gets, in order: Entry.Change(text), Entry.Same or Entry.Skip(reason).
        /// Runs on every key press: only read. Items that cannot be edited are not in the list it gets.</summary>
        public Func<IList<T>, JobValues, IEnumerable<Entry>> Plan;
        /// <summary>Changes or creates one thing. False when Revit refused it. An exception skips this item only.</summary>
        public Func<T, string, bool> Write;
        /// <summary>The value now, as text. Leave it out when the tool creates things.</summary>
        public Func<T, string> Old = item => "";
        /// <summary>What the preview calls the item. Default: its name and id.</summary>
        public Func<T, string> Name = DefaultName;
        public string Noun = "element";
        public string Plural;
        public string Verb = "Change";
        public string Done = "Changed";
        public IList<JobInput> Inputs = new List<JobInput>();
        /// <summary>A question such as "Which views do you want to rename?": opens a tick list first.</summary>
        public string Choose;
        /// <summary>The second column of the tick list.</summary>
        public Func<T, string> Detail = item => "";
        /// <summary>For a rename: the group in which names must differ, such as the view type.</summary>
        public Func<T, string> Unique;
        /// <summary>With Unique: all items that share the rule, also those not in the job.</summary>
        public IEnumerable<T> Everyone = new List<T>();
        /// <summary>False: also change elements in groups, secondary options, demolished or nested ones.</summary>
        public bool Traps = true;
        /// <summary>True: elements in groups are changed too. Only for a parameter that varies by group instance.</summary>
        public bool InGroups;
        /// <summary>True: when one item cannot be changed, none is. For a sequence of numbers.</summary>
        public bool AllOrNothing;
        /// <summary>A line for the end of the result.</summary>
        public string Note;

        public Result Run(ExternalCommandData commandData)
        {
            UIDocument uidoc = commandData.Application.ActiveUIDocument;
            Document doc = uidoc.Document;
            IntPtr owner = commandData.Application.MainWindowHandle;
            if (doc.IsReadOnly) return Stop("This model is read-only. Nothing was changed.");
            if (Items.Count == 0) return Stop("There are no " + (Plural ?? Noun + "s") + " to work on.");

            IList<T> items = Items;
            var blocked = new Dictionary<T, string>();
            foreach (T item in items) blocked[item] = item is Element ? JobRules.LockedReason(item as Element, Traps, InGroups) : null;
            if (Choose != null)
            {
                ICollection<ElementId> selected = uidoc.Selection.GetElementIds();
                List<PickRow> rows = items.Select(i => new PickRow(Name(i), i, Detail(i),
                    i is Element && selected.Contains((i as Element).Id), blocked[i])).ToList();
                IList<PickRow> chosen = PickList.Choose(owner, Choose, rows, "Choose", Noun, Plural);
                if (chosen == null || chosen.Count == 0) return Result.Cancelled;
                items = chosen.Select(row => (T)row.Value).ToList();
            }

            List<string> names = items.Select(Name).ToList(), old = items.Select(Old).ToList();
            List<string> reasons = items.Select(i => blocked[i]).ToList();
            List<T> free = items.Where(i => blocked[i] == null).ToList();
            List<string> groups = Unique == null ? null : items.Select(Unique).ToList();
            var inside = new HashSet<ElementId>(items.OfType<Element>().Select(e => e.Id));
            List<KeyValuePair<string, string>> others = Unique == null ? null : Everyone
                .Where(e => !(e is Element) || !inside.Contains((e as Element).Id))
                .Select(e => new KeyValuePair<string, string>(Unique(e), Old(e))).ToList();
            IList<Entry> entries = JobWindow.Ask(owner, Title, names, old,
                values =>
                {
                    IList<Entry> settled = JobPlan.Settle(old, reasons, Plan(free, values).ToList(), groups, others);
                    return AllOrNothing ? JobPlan.AllOrNothing(settled, names) : settled;
                },
                Inputs, Verb, Noun, Plural, new Remembered(Title));
            if (entries == null) return Result.Cancelled;

            var skipped = new List<ResultRow>();
            Action<int, string> skip = (i, why) =>
                skipped.Add(new ResultRow(names[i], why, items[i] is Element ? (items[i] as Element).Id : null));
            for (int i = 0; i < entries.Count; i++) if (entries[i].IsSkip) skip(i, entries[i].Reason);
            List<int> todo = Enumerable.Range(0, entries.Count).Where(i => entries[i].IsChange).ToList();

            bool borrowed = false;
            if (doc.IsWorkshared && !doc.IsDetached && todo.Any(i => items[i] is Element))
            {
                ICollection<ElementId> owned;
                try
                {
                    owned = WorksharingUtils.CheckoutElements(doc,
                        todo.Where(i => items[i] is Element).Select(i => (items[i] as Element).Id).ToList());
                }
                catch (Autodesk.Revit.Exceptions.ApplicationException)
                {
                    return Stop("Nothing was changed. The elements could not be borrowed from the central model. " +
                                "Reload Latest and run again.");
                }
                borrowed = owned.Count > 0;
                foreach (int i in todo.Where(i => items[i] is Element).ToList())
                {
                    ElementId id = (items[i] as Element).Id;        // the state from central is known only now
                    string reason = owned.Contains(id) ? Tools.StaleReason(doc, id) : "Could not be borrowed";
                    if (reason == null) continue;
                    skip(i, reason);
                    todo.Remove(i);
                    entries[i] = Entry.Same;
                }
            }

            string still = borrowed ? " The elements stay borrowed until you synchronize or relinquish them." : "";
            if (AllOrNothing && skipped.Count > 0)
                return Stop("Nothing was changed. " + skipped[0].Name + ": " + skipped[0].Reason + "." + still);

            ISet<int> waiting = groups == null ? new HashSet<int>() : JobPlan.NamesInTheWay(old, entries, groups);
            int changed = 0;
            bool finished, kept = false;
            var collector = new JobRules.WarningCollector();
            using (var t = new Transaction(doc, Title))
            {
                t.Start();
                try
                {
                    FailureHandlingOptions options = t.GetFailureHandlingOptions();
                    options.SetFailuresPreprocessor(collector);
                    t.SetFailureHandlingOptions(options);
                    foreach (int i in waiting)                      // so another element can take the name this one gives up
                        Write(items[i], "db-temp-" + (items[i] as Element).Id.IdValue());
                    finished = Progress.Run(owner, Title, todo, i =>
                    {
                        if (One(doc, items[i], entries[i].New)) { changed++; return; }
                        if (waiting.Contains(i)) Write(items[i], old[i]);       // an error here undoes the whole run
                        skip(i, "Revit refused '" + entries[i].New + "'");
                        if (AllOrNothing) throw new InvalidOperationException(names[i]);
                    }, Noun, Plural);
                    if (finished && changed > 0) kept = t.Commit() == TransactionStatus.Committed;
                    else t.RollBack();
                }
                catch (Exception)                                   // never the raw exception (always-on rule 7)
                {
                    if (t.HasStarted() && !t.HasEnded()) t.RollBack();
                    if (AllOrNothing && skipped.Count > 0)
                        return Stop("Nothing was changed. " + skipped[0].Name + ": " + skipped[0].Reason + "." + still);
                    return Stop("Nothing was changed. The run stopped before it finished, and everything was undone." + still);
                }
            }

            string headline = !finished ? "Cancelled. No " + (Plural ?? Noun + "s") + " were changed."
                : changed > 0 && !kept ? "Nothing was changed. Revit did not keep the change."
                : Results.Headline(changed, skipped.Count, Noun, Plural, Done);
            var notes = new List<string>();
            if (kept)
            {
                var kinds = collector.Warnings.GroupBy(w => w).OrderByDescending(g => g.Count()).ToList();
                notes.AddRange(kinds.Take(3).Select(g => "Revit warning (" + g.Count() + "x): " + g.Key));
                if (kinds.Count > 3) notes.Add("and " + Screens.Count(kinds.Count - 3, "more kind") + " of Revit warning");
                if (Note != null) notes.Add(Note);
                notes.Add("One Ctrl+Z undoes this whole change.");
            }
            else if (borrowed) notes.Add(still.Trim());
            IList<ResultRow> select = Results.Show(owner, Title, headline, finished ? skipped : new List<ResultRow>(),
                                                   Noun, Plural, string.Join("\n", notes));
            if (select.Count > 0) uidoc.Selection.SetElementIds(select.Select(row => (ElementId)row.Value).ToList());
            return kept || select.Count > 0 ? Result.Succeeded : Result.Cancelled;
        }

        /// <summary>One item in its own part of the transaction, so a refused one leaves nothing half done.</summary>
        private bool One(Document doc, T item, string text)
        {
            using (var part = new SubTransaction(doc))
            {
                part.Start();
                bool done;
                try { done = Write(item, text) && part.Commit() == TransactionStatus.Committed; }
                catch (Exception) { done = false; }         // this item only; it is listed as skipped
                if (!done && part.HasStarted() && !part.HasEnded()) part.RollBack();
                return done;
            }
        }

        private Result Stop(string text)
        {
            TaskDialog.Show(Title, text);
            return Result.Cancelled;
        }

        private static string DefaultName(T item)
        {
            var element = item as Element;
            return element == null ? item.ToString() : element.Name + " [" + element.Id.IdValue() + "]";
        }
    }

    public static class JobRules
    {
        /// <summary>Why this element cannot or should not be edited now, or null (cards 5 and 11).</summary>
        public static string LockedReason(Element element, bool traps = true, bool inGroups = false)
        {
            if (traps)
            {
                if (!inGroups && element.GroupId != ElementId.InvalidElementId) return "In a group - edit the group";
                DesignOption option = element.DesignOption;
                if (option != null && !option.IsPrimary) return "In design option '" + option.Name + "' (not primary)";
                if (element.HasPhases() && element.DemolishedPhaseId != ElementId.InvalidElementId) return "Demolished";
                var instance = element as FamilyInstance;
                if (instance != null && instance.SuperComponent != null) return "Nested in another family";
            }
            return Tools.WorksharingReason(element.Document, element.Id);
        }

        /// <summary>A Skip for a name Revit does not allow, or null when it is fine.</summary>
        public static Entry BadName(string text)
        {
            if (string.IsNullOrWhiteSpace(text)) return Entry.Skip("The new name is empty");
            return NamingUtils.IsValidName(text) ? null : Entry.Skip("'" + text + "' has a character Revit does not allow");
        }

        /// <summary>Keeps Revit's warnings for the result instead of one dialog each (card 4).</summary>
        internal class WarningCollector : IFailuresPreprocessor
        {
            public readonly List<string> Warnings = new List<string>();

            public FailureProcessingResult PreprocessFailures(FailuresAccessor accessor)
            {
                foreach (FailureMessageAccessor failure in accessor.GetFailureMessages())
                {
                    if (failure.GetSeverity() != FailureSeverity.Warning) continue;
                    Warnings.Add(failure.GetDescriptionText());
                    accessor.DeleteWarning(failure);
                }
                return FailureProcessingResult.Continue;
            }
        }
    }
}
