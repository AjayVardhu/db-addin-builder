// File: SetWallMarkToTypeNameCommand.cs
//
// Command: "Set Wall Marks to Type Name"
// Sets the Mark (instance parameter) of every wall in the model to the name of its wall Type.
//
// ASSUMPTIONS (nobody was available to ask, so these are stated here):
//  - Scope: the request says "every wall in the model", so the scope is the whole model and the
//    current selection is deliberately NOT used. Because it is whole-model, a count is shown and
//    the user must confirm before anything is written.
//  - "Wall" = elements of class Wall in this document: basic, curtain and stacked walls, including
//    the member walls of a stacked wall. Model-in-place walls are family instances and are not
//    included. Walls in linked models are not touched.
//  - Existing Mark values are overwritten. Walls whose Mark already equals the type name are
//    left alone and counted as "already correct".
//  - Revit years: 2021 to the newest release. Only API members that are the same in all of those
//    years are used (no ElementId.IntegerValue / .Value: ids are shown with ElementId.ToString()),
//    so no per-year compatibility helper is needed for this file. Build one DLL per Revit year
//    (.NET Framework 4.8 for 2021-2024, .NET 8 for 2025-2026, .NET 10 for 2027).
//  - No progress window: writing one text parameter is fast (thousands of walls per second) and
//    the skill's C# progress pattern is marked Untested. If runs on your models take more than
//    about 2 seconds, add the progress-with-Cancel window.
//  - No window of its own: only Revit TaskDialogs (modal), all called from Execute.
//
// KNOWN SIDE EFFECT, told to the user before writing:
//  - Walls of the same type get the same Mark, so Revit raises "duplicate Mark values" warnings.
//    They are collected and counted in the result instead of popping up one by one. They remain
//    in Manage > Review Warnings.
//
// VERIFIED: read only + the skill's static safety check (0 errors; 2 warnings "modeless .Show()" are
// false positives: both are TaskDialog.Show(), which is modal and runs inside Execute).
// NOT compiled, NOT run inside Revit.
// Check in Revit (2 minutes):
//  1. Open a model with 10+ walls of at least 2 types. Run the command, read the count, choose Yes.
//  2. Result dialog shows changed / already correct / skipped / warnings. Select a wall: Mark = type name.
//  3. Undo dropdown shows exactly one entry "Set wall Marks to type name"; one Ctrl+Z restores all old Marks.
//  4. Workshared model: have another user edit a wall without syncing; that wall must be listed as skipped.

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using Autodesk.Revit.Attributes;
using Autodesk.Revit.DB;
using Autodesk.Revit.UI;

namespace AV.WallMarks
{
    [Transaction(TransactionMode.Manual)]
    public class SetWallMarkToTypeNameCommand : IExternalCommand
    {
        private const string Title = "Set Wall Marks to Type Name";
        private const string UndoName = "Set wall Marks to type name";

        public Result Execute(ExternalCommandData commandData, ref string message, ElementSet elements)
        {
            try
            {
                UIDocument uidoc = commandData.Application.ActiveUIDocument;
                if (uidoc == null)
                {
                    TaskDialog.Show(Title, "Open a project first, then run this command again.");
                    return Result.Cancelled;
                }
                Document doc = uidoc.Document;

                if (doc.IsFamilyDocument)
                {
                    TaskDialog.Show(Title, "This is a family document. Open a project that contains walls.");
                    return Result.Cancelled;
                }
                if (doc.IsReadOnly)
                {
                    TaskDialog.Show(Title, "This model is read-only, so Marks cannot be changed.");
                    return Result.Cancelled;
                }

                // ---------- 1. Read and validate BEFORE any transaction ----------
                var plan = new List<Planned>();            // walls that will be written
                var skipped = new List<Skipped>();         // walls that will not, with the reason
                int alreadyCorrect = 0;
                int total = 0;

                var walls = new FilteredElementCollector(doc)
                    .OfClass(typeof(Wall))
                    .WhereElementIsNotElementType();

                foreach (Element e in walls)
                {
                    total++;
                    ElementId id = e.Id;

                    Element type = doc.GetElement(e.GetTypeId());
                    if (type == null)
                    {
                        skipped.Add(new Skipped(id, "Wall has no Type"));
                        continue;
                    }
                    string typeName = type.Name;

                    Parameter mark = e.get_Parameter(BuiltInParameter.ALL_MODEL_MARK);
                    if (mark == null)
                    {
                        skipped.Add(new Skipped(id, "Wall has no Mark parameter"));
                        continue;
                    }
                    if (string.Equals(mark.AsString() ?? string.Empty, typeName, StringComparison.Ordinal))
                    {
                        alreadyCorrect++;
                        continue;
                    }
                    if (mark.IsReadOnly)
                    {
                        skipped.Add(new Skipped(id, "Mark is read-only on this wall"));
                        continue;
                    }

                    // Worksharing: Mark is an instance parameter, so the wall itself is the id to check.
                    if (doc.IsWorkshared)
                    {
                        string owner;
                        CheckoutStatus status = WorksharingUtils.GetCheckoutStatus(doc, id, out owner);
                        if (status == CheckoutStatus.OwnedByOtherUser)
                        {
                            skipped.Add(new Skipped(id, "Owned by " + owner));
                            continue;
                        }
                        ModelUpdatesStatus updates = WorksharingUtils.GetModelUpdatesStatus(doc, id);
                        if (updates == ModelUpdatesStatus.UpdatedInCentral ||
                            updates == ModelUpdatesStatus.DeletedInCentral)
                        {
                            skipped.Add(new Skipped(id, "Changed in central - Reload Latest first"));
                            continue;
                        }
                    }

                    plan.Add(new Planned(id, typeName));
                }

                if (total == 0)
                {
                    TaskDialog.Show(Title, "This model contains no walls. Nothing was changed.");
                    return Result.Cancelled;
                }
                if (plan.Count == 0)
                {
                    ShowResult(uidoc, 0, alreadyCorrect, skipped, new List<string>(),
                        "No wall needs a new Mark. Nothing was changed.");
                    return Result.Cancelled;
                }

                // ---------- 2. Whole-model scope: show the count and ask first ----------
                var confirm = new TaskDialog(Title);
                confirm.MainInstruction = string.Format(
                    "Set Mark to the Type name on {0:N0} walls in the whole model?", plan.Count);
                var info = new StringBuilder();
                info.AppendFormat("Walls in the model: {0:N0}\n", total);
                info.AppendFormat("Will be changed: {0:N0}\n", plan.Count);
                info.AppendFormat("Already correct: {0:N0}\n", alreadyCorrect);
                if (skipped.Count > 0)
                {
                    info.AppendFormat("Will be skipped: {0:N0}\n", skipped.Count);
                    AppendGrouped(info, skipped.Select(s => s.Reason));
                }
                info.Append("\nExisting Mark values are overwritten. Walls of the same Type will share " +
                            "a Mark, so Revit will record duplicate Mark warnings (listed in the result). " +
                            "One Undo reverses the whole change.");
                confirm.MainContent = info.ToString();
                confirm.CommonButtons = TaskDialogCommonButtons.Yes | TaskDialogCommonButtons.No;
                confirm.DefaultButton = TaskDialogResult.Yes;
                if (confirm.Show() != TaskDialogResult.Yes)
                    return Result.Cancelled;      // model untouched

                // ---------- 3. One transaction = one Undo entry ----------
                int changed = 0;
                var collector = new WarningCollector();
                TransactionStatus commitStatus;

                using (var t = new Transaction(doc, UndoName))
                {
                    t.Start();
                    FailureHandlingOptions opts = t.GetFailureHandlingOptions();
                    opts.SetFailuresPreprocessor(collector);
                    t.SetFailureHandlingOptions(opts);

                    foreach (Planned p in plan)
                    {
                        // Re-fetch by id; the ownership check above was only a snapshot,
                        // so a single wall may still refuse the write.
                        try
                        {
                            Element wall = doc.GetElement(p.Id);
                            Parameter mark = wall == null ? null : wall.get_Parameter(BuiltInParameter.ALL_MODEL_MARK);
                            if (mark != null && !mark.IsReadOnly && mark.Set(p.TypeName))
                                changed++;
                            else
                                skipped.Add(new Skipped(p.Id, "Revit did not accept the new Mark"));
                        }
                        catch (Exception ex)
                        {
                            Log(ex);
                            skipped.Add(new Skipped(p.Id, "Could not be edited (see log)"));
                        }
                    }

                    commitStatus = t.Commit();
                }

                if (commitStatus != TransactionStatus.Committed)
                {
                    // An error dialog was cancelled or Revit rolled back: the model is unchanged.
                    TaskDialog.Show(Title,
                        "Revit could not complete the change, so it was rolled back. No wall Marks were changed.");
                    return Result.Cancelled;
                }

                // ---------- 4. Result: changed, skipped (why), warnings (grouped) ----------
                ShowResult(uidoc, changed, alreadyCorrect, skipped, collector.Warnings,
                    string.Format("Mark set to the Type name on {0:N0} walls.", changed));
                return Result.Succeeded;
            }
            catch (Exception ex)
            {
                // Never show a raw exception: details go to the log, the user gets a next action.
                // Any open transaction was disposed by its using block, which rolls it back.
                string logPath = Log(ex);
                message = "Set Wall Marks to Type Name stopped unexpectedly and no wall Marks were changed. " +
                          "Details were written to " + logPath + " - send that file to the tool's author.";
                return Result.Failed;
            }
        }

        private static void ShowResult(UIDocument uidoc, int changed, int alreadyCorrect,
            List<Skipped> skipped, List<string> warnings, string headline)
        {
            var text = new StringBuilder();
            text.AppendFormat("Changed: {0:N0}\n", changed);
            text.AppendFormat("Already correct: {0:N0}\n", alreadyCorrect);
            text.AppendFormat("Skipped: {0:N0}\n", skipped.Count);
            AppendGrouped(text, skipped.Select(s => s.Reason));
            text.AppendFormat("Warnings: {0:N0}\n", warnings.Count);
            AppendGrouped(text, warnings);
            if (warnings.Count > 0)
                text.Append("Warnings stay listed under Manage > Review Warnings.\n");

            var result = new TaskDialog(Title);
            result.MainInstruction = headline;
            result.MainContent = text.ToString();
            result.CommonButtons = TaskDialogCommonButtons.Close;
            result.DefaultButton = TaskDialogResult.Close;
            if (skipped.Count > 0)
            {
                result.AddCommandLink(TaskDialogCommandLinkId.CommandLink1,
                    string.Format("Select the {0:N0} skipped walls", skipped.Count));
                // Ids for the record (ElementId.ToString() is the id number in every Revit year).
                result.ExpandedContent = "Skipped wall ids:\n" + string.Join("\n",
                    skipped.Take(50).Select(s => s.Id.ToString() + " - " + s.Reason)) +
                    (skipped.Count > 50 ? string.Format("\n... and {0:N0} more", skipped.Count - 50) : string.Empty);
            }

            if (result.Show() == TaskDialogResult.CommandLink1)
                uidoc.Selection.SetElementIds(skipped.Select(s => s.Id).ToList());
        }

        private static void AppendGrouped(StringBuilder sb, IEnumerable<string> items)
        {
            foreach (var g in items.GroupBy(x => x).OrderByDescending(g => g.Count()))
                sb.AppendFormat("   - {0}: {1:N0}\n", g.Key, g.Count());
        }

        private static string Log(Exception ex)
        {
            string path = Path.Combine(Path.GetTempPath(), "SetWallMarkToTypeName.log");
            try { File.AppendAllText(path, DateTime.Now.ToString("s") + "  " + ex + Environment.NewLine); }
            catch { /* logging must never break the command */ }
            return path;
        }

        private sealed class Planned
        {
            public readonly ElementId Id;
            public readonly string TypeName;
            public Planned(ElementId id, string typeName) { Id = id; TypeName = typeName; }
        }

        private sealed class Skipped
        {
            public readonly ElementId Id;
            public readonly string Reason;
            public Skipped(ElementId id, string reason) { Id = id; Reason = reason; }
        }
    }

    /// <summary>
    /// Collects Revit warnings raised by the batch write (for example duplicate Mark values) so they
    /// are reported once in the result instead of as repeated dialogs. Errors are left for Revit to show.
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
