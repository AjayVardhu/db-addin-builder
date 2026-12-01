// Rename every Level to UPPER CASE in the active (workshared or not) model.
// Assumptions (not confirmed by the user):
//  - Revit 2021-2027, C# add-in, command with no window.
//  - Scope is the whole model's levels (all levels in the open document; links are not searched).
//  - Upper case uses the invariant culture so the result is the same on every PC.
//  - Levels whose upper-case name would clash with another level are skipped and reported
//    (level names must be unique, case-insensitively).
//  - Views named after levels are not renamed (the API does not offer Revit's "rename views" prompt).
// Verified: read by eye only. Not compiled, not run in Revit.
using System;
using System.Collections.Generic;
using System.Linq;
using Autodesk.Revit.Attributes;
using Autodesk.Revit.DB;
using Autodesk.Revit.UI;

namespace Db.LevelTools
{
    [Transaction(TransactionMode.Manual)]
    public class LevelsToUpperCaseCommand : IExternalCommand
    {
        public Result Execute(ExternalCommandData commandData, ref string message, ElementSet elements)
        {
            Document doc = commandData.Application.ActiveUIDocument.Document;

            // 1. Plan: read only, before any transaction.
            var skipped = new List<string>();               // "name - reason"
            var plan = new List<KeyValuePair<ElementId, string>>(); // id -> new name
            int alreadyUpper = 0;

            List<Level> levels = new FilteredElementCollector(doc)
                .OfClass(typeof(Level)).Cast<Level>().ToList();

            // Names that will exist after the run, to catch clashes (Revit compares case-insensitively).
            var taken = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            foreach (Level l in levels) taken.Add(l.Name);

            var wanted = new Dictionary<string, ElementId>(StringComparer.OrdinalIgnoreCase);
            foreach (Level level in levels.OrderBy(l => l.Name, StringComparer.Ordinal))
            {
                string upper = level.Name.ToUpperInvariant();
                if (upper == level.Name) { alreadyUpper++; continue; }

                // Another level already has this name apart from case, or two levels map to the same name.
                bool clash = levels.Any(o => o.Id != level.Id &&
                                 string.Equals(o.Name, upper, StringComparison.OrdinalIgnoreCase));
                if (clash || wanted.ContainsKey(upper))
                {
                    skipped.Add(level.Name + " - another level would get the same name");
                    continue;
                }
                wanted[upper] = level.Id;
                plan.Add(new KeyValuePair<ElementId, string>(level.Id, upper));
            }

            // 2. Worksharing: skip levels owned by others, then borrow the rest in ONE call before Start().
            if (doc.IsWorkshared && plan.Count > 0)
            {
                var editable = new List<KeyValuePair<ElementId, string>>();
                foreach (var item in plan)
                {
                    string name = doc.GetElement(item.Key).Name;
                    string owner;
                    CheckoutStatus status = WorksharingUtils.GetCheckoutStatus(doc, item.Key, out owner);
                    if (status == CheckoutStatus.OwnedByOtherUser)
                    {
                        skipped.Add(name + " - owned by " + owner);
                        continue;
                    }
                    ModelUpdatesStatus updates = WorksharingUtils.GetModelUpdatesStatus(doc, item.Key);
                    if (updates == ModelUpdatesStatus.UpdatedInCentral ||
                        updates == ModelUpdatesStatus.DeletedInCentral)
                    {
                        skipped.Add(name + " - changed in central, Reload Latest first");
                        continue;
                    }
                    editable.Add(item);
                }

                if (editable.Count > 0)
                {
                    try
                    {
                        ICollection<ElementId> borrowed =
                            WorksharingUtils.CheckoutElements(doc, editable.Select(e => e.Key).ToList());
                        var owned = new HashSet<ElementId>(borrowed);
                        foreach (var item in editable.Where(e => !owned.Contains(e.Key)))
                            skipped.Add(doc.GetElement(item.Key).Name + " - another user took it");
                        editable = editable.Where(e => owned.Contains(e.Key)).ToList();
                    }
                    catch (Exception)
                    {
                        TaskDialog.Show("Levels to upper case",
                            "The central model could not be reached. Nothing was changed.");
                        return Result.Cancelled;
                    }
                }
                plan = editable;
            }

            // 3. Write: one transaction = one Undo entry. Count only after Committed.
            int changed = 0;
            if (plan.Count > 0)
            {
                using (var t = new Transaction(doc, "Rename levels to upper case"))
                {
                    t.Start();
                    var done = 0;
                    foreach (var item in plan)
                    {
                        Level level = doc.GetElement(item.Key) as Level;
                        if (level == null) continue;
                        try
                        {
                            level.Name = item.Value;
                            done++;
                        }
                        catch (Exception)
                        {
                            skipped.Add(level.Name + " - Revit refused the name");
                        }
                    }

                    if (t.Commit() == TransactionStatus.Committed) changed = done;
                    else skipped.Add("Revit did not keep the change. Nothing was changed.");
                }
            }

            // 4. Result: changed, skipped and why.
            string text = changed + " level(s) renamed to upper case.\n" +
                          alreadyUpper + " already upper case.\n" +
                          skipped.Count + " skipped.";
            if (skipped.Count > 0)
                text += "\n\nSkipped:\n" + string.Join("\n", skipped.Take(30)) +
                        (skipped.Count > 30 ? "\n... and " + (skipped.Count - 30) + " more" : "");
            if (new FilteredElementCollector(doc).OfClass(typeof(RevitLinkInstance)).GetElementCount() > 0)
                text += "\n\nLinked models were not changed.";
            TaskDialog.Show("Levels to upper case", text);
            return Result.Succeeded;
        }
    }
}
