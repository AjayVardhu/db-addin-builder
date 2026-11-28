// File: RenumberDoorsCommand.cs
//
// Renumber Doors - sets the Mark of doors to 1..N, ordered left to right as seen in the active view.
//
// ASSUMPTIONS (nobody was available to ask, so each is stated here):
//  1. Target: a C# IExternalCommand, no window of its own (only Revit TaskDialogs). Revit 2021 to the
//     newest release. The only member that differs between those years is the ElementId number; it is
//     isolated in Compat.cs below. Build with the constant REVIT2024_OR_GREATER for Revit 2024+.
//  2. Scope: "all doors in the active view" is the default. If doors are already selected when the
//     command starts, only those are renumbered (Revit convention: respect the selection). The scope
//     and the count are shown, and the user confirms, before anything is written.
//  3. "Left to right" means along the active view's right direction (screen left to screen right),
//     measured at the door's insertion point (bounding-box centre if it has none). Ties (doors stacked
//     exactly above each other) go top to bottom of the view, then by element id.
//  4. Doors that cannot be edited (owned by another user, out of date with central, read-only Mark) are
//     skipped, keep their old Mark, and do NOT consume a number: the doors that are changed get
//     1..N with no gaps. Skipped doors are reported and can be selected from the result dialog.
//  5. Doors outside the scope are not touched. If one of them already has a Mark between 1 and N, Revit
//     will record a duplicate-Mark warning; this is counted and shown before the user confirms.
//  6. No progress bar: the doors of one view are normally far below the ~200 element / 2 second mark.
//  7. Only doors in the host model; doors in linked models cannot be written.
//
// SAFETY CHECK (scripts/db_check.py): 0 errors, 3 warnings "modeless-no-event". All three are
// TaskDialog.Show(), which is a modal Revit dialog, not a modeless window - acceptable, no ExternalEvent needed.
//
// VERIFIED: read against the skill's cards and its safety check only. Not compiled, not run in Revit.
// In-Revit check: open a plan with 10+ doors, run the command, confirm. Expect Marks 1..N rising from
// left to right, exactly one "Renumber doors" entry in the Undo list, and one Ctrl+Z restoring all Marks.

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Autodesk.Revit.Attributes;
using Autodesk.Revit.DB;
using Autodesk.Revit.UI;

namespace DbAddin.RenumberDoors
{
    [Transaction(TransactionMode.Manual)]
    public class RenumberDoorsCommand : IExternalCommand
    {
        private const string Title = "Renumber Doors";

        public Result Execute(ExternalCommandData commandData, ref string message, ElementSet elements)
        {
            try
            {
                return Run(commandData.Application);
            }
            catch (Exception ex)
            {
                // Never show a raw exception: details go to a log, the user gets the next action.
                string logPath = WriteLog(ex);
                var td = new TaskDialog(Title)
                {
                    MainInstruction = "The doors could not be renumbered.",
                    MainContent = "No door Mark was changed. Try again in a plan, section, elevation or 3D view. "
                                + "If it happens again, send this log file to the tool's author:\n" + logPath
                };
                td.Show();
                return Result.Cancelled; // nothing was committed; the user has already been told
            }
        }

        private static Result Run(UIApplication uiapp)
        {
            UIDocument uidoc = uiapp.ActiveUIDocument;
            if (uidoc == null)
            {
                TaskDialog.Show(Title, "Open a project and a view that shows doors, then run the command again.");
                return Result.Cancelled;
            }

            Document doc = uidoc.Document;
            View view = doc.ActiveView;

            if (doc.IsFamilyDocument || view == null || view.IsTemplate
                || view is ViewSchedule || view is ViewSheet)
            {
                TaskDialog.Show(Title,
                    "Open a plan, section, elevation or 3D view of a project that shows the doors, "
                    + "then run the command again.");
                return Result.Cancelled;
            }

            // ---------- 1. Scope (read only) ----------
            ICollection<ElementId> selectedIds = uidoc.Selection.GetElementIds();
            List<Element> selectedDoors = selectedIds
                .Select(id => doc.GetElement(id))
                .Where(IsDoorInstance)
                .ToList();

            List<Element> doors;
            string scopeText;
            if (selectedDoors.Count > 0)
            {
                doors = selectedDoors;
                int ignored = selectedIds.Count - selectedDoors.Count;
                scopeText = selectedDoors.Count + " selected door(s)"
                          + (ignored > 0 ? " (" + ignored + " selected element(s) that are not doors are ignored)" : "");
            }
            else
            {
                doors = new FilteredElementCollector(doc, view.Id)
                    .OfCategory(BuiltInCategory.OST_Doors)
                    .OfClass(typeof(FamilyInstance))
                    .ToList();
                scopeText = (selectedIds.Count > 0 ? "No doors in the selection - " : "No selection - ")
                          + "all " + doors.Count + " door(s) in the active view \"" + view.Name + "\"";
            }

            if (doors.Count == 0)
            {
                TaskDialog.Show(Title, "The active view \"" + view.Name + "\" shows no doors. Nothing was changed.");
                return Result.Cancelled;
            }

            // ---------- 2. Validate and order (read only, before the transaction) ----------
            XYZ right = view.RightDirection;
            XYZ up = view.UpDirection;

            var skipped = new List<Skip>();
            var candidates = new List<Candidate>();

            foreach (Element door in doors)
            {
                ElementId id = door.Id;

                Parameter mark = door.get_Parameter(BuiltInParameter.ALL_MODEL_MARK);
                if (mark == null || mark.IsReadOnly)
                {
                    skipped.Add(new Skip(id, "Mark is read-only"));
                    continue;
                }

                if (doc.IsWorkshared)
                {
                    string owner;
                    if (WorksharingUtils.GetCheckoutStatus(doc, id, out owner) == CheckoutStatus.OwnedByOtherUser)
                    {
                        skipped.Add(new Skip(id, "Owned by " + owner));
                        continue;
                    }

                    ModelUpdatesStatus updates = WorksharingUtils.GetModelUpdatesStatus(doc, id);
                    if (updates == ModelUpdatesStatus.UpdatedInCentral || updates == ModelUpdatesStatus.DeletedInCentral)
                    {
                        skipped.Add(new Skip(id, "Changed in central - Reload Latest first"));
                        continue;
                    }
                }

                XYZ point = GetPosition(door, view);
                if (point == null)
                {
                    skipped.Add(new Skip(id, "No position in this view"));
                    continue;
                }

                candidates.Add(new Candidate
                {
                    Id = id,
                    // Rounded only to remove floating-point noise so that stacked doors tie cleanly.
                    Across = Math.Round(point.DotProduct(right), 6),
                    Upward = Math.Round(point.DotProduct(up), 6)
                });
            }

            List<Candidate> ordered = candidates
                .OrderBy(c => c.Across)                 // left to right
                .ThenByDescending(c => c.Upward)        // tie: top to bottom
                .ThenBy(c => Compat.IdNumber(c.Id))     // tie: stable
                .ToList();

            if (ordered.Count == 0)
            {
                ShowResult(uidoc, "No door Mark was changed.", 0, skipped, new List<string>());
                return Result.Cancelled;
            }

            // Prevent surprises: doors outside the scope that already use a Mark from 1..N.
            int outsideConflicts = CountOutsideConflicts(doc, ordered, ordered.Count);

            // ---------- 3. Say what will happen, then confirm ----------
            string content = "Scope: " + scopeText + ".\n\n"
                + ordered.Count + " door(s) will get Mark 1 to " + ordered.Count
                + ", left to right in this view. Their current Mark values are replaced.";
            if (skipped.Count > 0)
                content += "\n\n" + skipped.Count + " door(s) cannot be changed and will be skipped:\n"
                         + GroupLines(skipped.Select(s => s.Reason));
            if (outsideConflicts > 0)
                content += "\n\n" + outsideConflicts + " door(s) outside this scope already use a Mark between 1 and "
                         + ordered.Count + ". Revit will record duplicate Mark warnings for them.";

            var confirm = new TaskDialog(Title)
            {
                MainInstruction = "Change Mark on " + ordered.Count + " door(s)?",
                MainContent = content,
                CommonButtons = TaskDialogCommonButtons.Ok | TaskDialogCommonButtons.Cancel,
                DefaultButton = TaskDialogResult.Ok,
                FooterText = "One Undo (Ctrl+Z) reverses the whole renumbering."
            };
            if (confirm.Show() != TaskDialogResult.Ok)
                return Result.Cancelled; // nothing written

            // ---------- 4. Write: one transaction = one Undo entry ----------
            var collector = new WarningCollector();
            int changed = 0;
            bool committed;

            using (var t = new Transaction(doc, "Renumber doors"))
            {
                t.Start();

                FailureHandlingOptions opts = t.GetFailureHandlingOptions();
                opts.SetFailuresPreprocessor(collector);
                t.SetFailureHandlingOptions(opts);

                int next = 1;
                foreach (Candidate c in ordered)
                {
                    // Re-fetch by id; the ownership check above was only a snapshot.
                    Element door = doc.GetElement(c.Id);
                    Parameter mark = door == null ? null : door.get_Parameter(BuiltInParameter.ALL_MODEL_MARK);
                    bool ok = false;
                    try
                    {
                        ok = mark != null && !mark.IsReadOnly && mark.Set(next.ToString());
                    }
                    catch (Autodesk.Revit.Exceptions.ApplicationException)
                    {
                        ok = false; // e.g. the door was borrowed by someone since the check
                    }

                    if (ok)
                    {
                        next++;      // a number is used only when the write succeeded: no gaps
                        changed++;
                    }
                    else
                    {
                        skipped.Add(new Skip(c.Id, "Could not be edited"));
                    }
                }

                committed = t.Commit() == TransactionStatus.Committed;
            }

            // ---------- 5. Result: changed, skipped (why), warnings (grouped) ----------
            if (!committed)
            {
                ShowResult(uidoc,
                    "Revit rolled the change back. No door Mark was changed.",
                    0, skipped, collector.Warnings);
                return Result.Cancelled;
            }

            ShowResult(uidoc,
                "Mark changed on " + changed + " door(s): 1 to " + changed + ", left to right.",
                changed, skipped, collector.Warnings);
            return Result.Succeeded;
        }

        private static bool IsDoorInstance(Element e)
        {
            return e is FamilyInstance
                && e.Category != null
                && Compat.IdNumber(e.Category.Id) == (long)(int)BuiltInCategory.OST_Doors;
        }

        /// <summary>Insertion point of the door, or the centre of its bounding box; null if neither exists.</summary>
        private static XYZ GetPosition(Element door, View view)
        {
            var lp = door.Location as LocationPoint;
            if (lp != null) return lp.Point;

            BoundingBoxXYZ box = door.get_BoundingBox(view) ?? door.get_BoundingBox(null);
            if (box == null) return null;

            XYZ centre = (box.Min + box.Max) * 0.5;
            return box.Transform == null ? centre : box.Transform.OfPoint(centre);
        }

        /// <summary>Doors NOT being renumbered whose Mark is already one of "1".."count".</summary>
        private static int CountOutsideConflicts(Document doc, List<Candidate> targets, int count)
        {
            var targetIds = new HashSet<long>(targets.Select(c => Compat.IdNumber(c.Id)));
            int conflicts = 0;

            foreach (Element e in new FilteredElementCollector(doc)
                         .OfCategory(BuiltInCategory.OST_Doors)
                         .OfClass(typeof(FamilyInstance)))
            {
                if (targetIds.Contains(Compat.IdNumber(e.Id))) continue;

                Parameter p = e.get_Parameter(BuiltInParameter.ALL_MODEL_MARK);
                string value = p == null ? null : p.AsString();
                int n;
                if (!string.IsNullOrEmpty(value)
                    && int.TryParse(value.Trim(), out n)
                    && n >= 1 && n <= count
                    && n.ToString() == value.Trim())
                {
                    conflicts++;
                }
            }
            return conflicts;
        }

        private static void ShowResult(UIDocument uidoc, string headline, int changed,
                                       List<Skip> skipped, List<string> warnings)
        {
            string content = "Changed: " + changed
                           + "\nSkipped: " + skipped.Count
                           + (skipped.Count > 0 ? "\n" + GroupLines(skipped.Select(s => s.Reason)) : "")
                           + "\nWarnings: " + warnings.Count
                           + (warnings.Count > 0 ? "\n" + GroupLines(warnings) : "");

            var td = new TaskDialog(Title)
            {
                MainInstruction = headline,
                MainContent = content,
                CommonButtons = TaskDialogCommonButtons.Close,
                DefaultButton = TaskDialogResult.Close
            };

            if (warnings.Count > 0)
                td.FooterText = "The warnings stay listed under Manage > Review Warnings.";

            if (skipped.Count > 0)
            {
                const int maxRows = 20;
                td.ExpandedContent = "Skipped doors (element id - reason):\n"
                    + string.Join("\n", skipped.Take(maxRows)
                        .Select(s => "  " + Compat.IdNumber(s.Id) + " - " + s.Reason))
                    + (skipped.Count > maxRows ? "\n  ... and " + (skipped.Count - maxRows) + " more" : "");
                td.AddCommandLink(TaskDialogCommandLinkId.CommandLink1,
                    "Select the " + skipped.Count + " skipped door(s)",
                    "Closes this message and selects them so they can be fixed or renumbered by hand.");
            }

            if (td.Show() == TaskDialogResult.CommandLink1)
                uidoc.Selection.SetElementIds(skipped.Select(s => s.Id).ToList());
        }

        /// <summary>"  Owned by anna: 3" style lines, most frequent first.</summary>
        private static string GroupLines(IEnumerable<string> texts)
        {
            return string.Join("\n", texts
                .GroupBy(x => x)
                .OrderByDescending(g => g.Count())
                .Select(g => "  " + g.Key + ": " + g.Count()));
        }

        private static string WriteLog(Exception ex)
        {
            string path = Path.Combine(Path.GetTempPath(), "RenumberDoors.log");
            try
            {
                File.AppendAllText(path, DateTime.Now.ToString("s") + Environment.NewLine + ex + Environment.NewLine);
            }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
            return path;
        }

        private class Candidate
        {
            public ElementId Id;     // ids only; elements are re-fetched when written
            public double Across;    // position along the view's right direction (internal, never shown)
            public double Upward;    // position along the view's up direction (internal, never shown)
        }

        private class Skip
        {
            public readonly ElementId Id;
            public readonly string Reason;
            public Skip(ElementId id, string reason) { Id = id; Reason = reason; }
        }
    }

    /// <summary>
    /// Collects Revit warnings (for example "Elements have duplicate 'Mark' values") instead of letting
    /// Revit show a dialog per warning. They stay recorded in the model and are listed in the result.
    /// Errors are left alone on purpose: Revit shows them and the user decides.
    /// </summary>
    public class WarningCollector : IFailuresPreprocessor
    {
        public List<string> Warnings { get; } = new List<string>();

        public FailureProcessingResult PreprocessFailures(FailuresAccessor accessor)
        {
            foreach (FailureMessageAccessor f in accessor.GetFailureMessages())
            {
                if (f.GetSeverity() == FailureSeverity.Warning)
                {
                    Warnings.Add(f.GetDescriptionText());
                    accessor.DeleteWarning(f);
                }
            }
            return FailureProcessingResult.Continue;
        }
    }
}

// File: Compat.cs
//
// The one place where Revit years differ for this command.
// Define REVIT2024_OR_GREATER in the builds for Revit 2024 and later (ElementId became 64-bit there;
// IntegerValue is deprecated from 2024 and, per the skill's version matrix, removed in 2026).
// Check for your year: in the Revit API help, look up ElementId.Value - it exists from 2024 on.

namespace DbAddin.RenumberDoors
{
    internal static class Compat
    {
        /// <summary>Element id as a number in any supported Revit year.</summary>
        public static long IdNumber(Autodesk.Revit.DB.ElementId id)
        {
#if REVIT2024_OR_GREATER
            return id.Value;
#else
            return id.IntegerValue; // Revit 2021-2023 only; isolated here on purpose
#endif
        }
    }
}
