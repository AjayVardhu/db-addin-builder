// A command that writes: one undo step, skips what it cannot edit, reports exactly what changed.
// Edit the three settings below, then replace the line marked "the write" with your own change.
using System;
using System.Collections.Generic;
using Autodesk.Revit.Attributes;
using Autodesk.Revit.DB;
using Autodesk.Revit.UI;

namespace DbStarter
{
    [Transaction(TransactionMode.Manual)]
    public class WriteCommand : IExternalCommand
    {
        private const string Title = "Set Comments";
        private const BuiltInParameter Target = BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS;
        private const string NewValue = "CHECKED";

        public Result Execute(ExternalCommandData commandData, ref string message, ElementSet elements)
        {
            UIDocument uidoc = commandData.Application.ActiveUIDocument;
            Document doc = uidoc.Document;

            string scope;
            ICollection<ElementId> targets = Tools.Targets(uidoc, Title, out scope);
            if (targets == null) return Result.Cancelled;

            // Decide first, write later: everything that cannot be written is listed with its reason.
            var editable = new List<ElementId>();
            var skipped = new List<KeyValuePair<ElementId, string>>();
            foreach (ElementId id in targets)
            {
                Parameter p = doc.GetElement(id).get_Parameter(Target);
                string reason =
                    p == null ? "No Comments parameter" :
                    p.IsReadOnly ? "Comments is read-only" :
                    p.StorageType != StorageType.String ? "Comments is not a text parameter" :
                    p.AsString() == NewValue ? "Already '" + NewValue + "'" :
                    Tools.WorksharingReason(doc, id);
                if (reason == null) editable.Add(id);
                else skipped.Add(new KeyValuePair<ElementId, string>(id, reason));
            }

            if (editable.Count == 0)
            {
                if (Tools.Report(Title, "Nothing to change. " + targets.Count + " element(s) checked.", skipped))
                    uidoc.Selection.SetElementIds(Ids(skipped));
                return Result.Succeeded;        // nothing was written, and the selection change must be kept
            }

            var confirm = new TaskDialog(Title);
            confirm.MainInstruction = "Set Comments to '" + NewValue + "' on " + editable.Count +
                                      " element(s) from the " + scope + "?";
            if (skipped.Count > 0)
                confirm.MainContent = skipped.Count + " element(s) will be skipped. The reasons are listed afterwards.";
            // Buttons that say what happens, not Yes and No (references/ux-patterns.md).
            confirm.AddCommandLink(TaskDialogCommandLinkId.CommandLink1, "Set Comments on " + editable.Count + " element(s)");
            confirm.CommonButtons = TaskDialogCommonButtons.Cancel;
            confirm.DefaultButton = TaskDialogResult.Cancel;
            if (confirm.Show() != TaskDialogResult.CommandLink1) return Result.Cancelled;

            int changed = 0;
            using (var t = new Transaction(doc, "Set Comments on elements"))      // the name shown in Undo
            {
                t.Start();
                try
                {
                    foreach (ElementId id in editable)
                    {
                        bool done;
                        try { done = doc.GetElement(id).get_Parameter(Target).Set(NewValue); }     // <- the write
                        catch (Autodesk.Revit.Exceptions.ApplicationException) { done = false; }   // this element only
                        if (done) changed++;
                        else skipped.Add(new KeyValuePair<ElementId, string>(id, "Revit refused the value"));
                    }
                    if (t.Commit() != TransactionStatus.Committed) changed = -1;      // count only what Revit kept
                }
                catch (Exception)
                {
                    if (t.HasStarted() && !t.HasEnded()) t.RollBack();
                    // Revit shows this text. Never the raw exception (always-on rule 7).
                    message = "Nothing was changed. The change stopped before it finished. Check the selected elements and run again.";
                    return Result.Failed;
                }
            }

            if (changed < 0)
            {
                TaskDialog.Show(Title, "Nothing was changed. Revit did not keep the change; " +
                                       "the warning or error it showed explains why.");
                return Result.Cancelled;        // already explained above; Cancelled shows no second dialog
            }

            if (Tools.Report(Title, "Changed: " + changed + "   Skipped: " + skipped.Count + "   Scope: " + scope +
                                    "\nOne Ctrl+Z undoes this whole change.", skipped))
                uidoc.Selection.SetElementIds(Ids(skipped));
            return Result.Succeeded;
        }

        private static ICollection<ElementId> Ids(IEnumerable<KeyValuePair<ElementId, string>> skipped)
        {
            var ids = new List<ElementId>();
            foreach (KeyValuePair<ElementId, string> item in skipped) ids.Add(item.Key);
            return ids;
        }
    }
}
