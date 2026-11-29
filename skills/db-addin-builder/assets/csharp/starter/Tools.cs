// Helpers shared by the commands: what to work on, what must be skipped, how to report.
using System.Collections.Generic;
using System.Text;
using Autodesk.Revit.DB;
using Autodesk.Revit.UI;

namespace DbStarter
{
    public static class Tools
    {
        /// <summary>
        /// The ids to work on: the selection if there is one, otherwise (after asking) what is visible
        /// in the active view. Returns null when the user says no. scope says which one was used.
        /// </summary>
        public static ICollection<ElementId> Targets(UIDocument uidoc, string title, out string scope)
        {
            ICollection<ElementId> selected = uidoc.Selection.GetElementIds();
            if (selected.Count > 0)
            {
                scope = "selection";
                return selected;
            }

            scope = "active view";
            var ask = new TaskDialog(title);
            ask.MainInstruction = "Nothing is selected.";
            ask.MainContent = "Use every element visible in the active view instead?";
            ask.CommonButtons = TaskDialogCommonButtons.Yes | TaskDialogCommonButtons.No;
            ask.DefaultButton = TaskDialogResult.No;
            if (ask.Show() != TaskDialogResult.Yes) return null;

            return new FilteredElementCollector(uidoc.Document, uidoc.ActiveView.Id)
                .WhereElementIsNotElementType()
                .ToElementIds();
        }

        /// <summary>Why a workshared element cannot be edited now, or null if it can.</summary>
        public static string WorksharingReason(Document doc, ElementId id)
        {
            if (!doc.IsWorkshared) return null;

            string owner;
            if (WorksharingUtils.GetCheckoutStatus(doc, id, out owner) == CheckoutStatus.OwnedByOtherUser)
                return "Owned by " + owner;

            ModelUpdatesStatus updates = WorksharingUtils.GetModelUpdatesStatus(doc, id);
            if (updates == ModelUpdatesStatus.UpdatedInCentral || updates == ModelUpdatesStatus.DeletedInCentral)
                return "Changed in central - Reload Latest first";

            return null;
        }

        /// <summary>
        /// The result every command ends with: a headline, then the skipped elements and why.
        /// Returns true when the user asks to have the skipped elements selected.
        /// </summary>
        public static bool Report(string title, string headline, IList<KeyValuePair<ElementId, string>> skipped)
        {
            var dialog = new TaskDialog(title);
            dialog.MainInstruction = headline;
            if (skipped != null && skipped.Count > 0)
            {
                var text = new StringBuilder();
                int shown = 0;
                foreach (KeyValuePair<ElementId, string> item in skipped)
                {
                    if (shown++ == 20) break;
                    text.AppendLine("Id " + item.Key.IdValue() + ": " + item.Value);
                }
                if (skipped.Count > 20) text.AppendLine("... and " + (skipped.Count - 20) + " more");
                dialog.MainContent = "Skipped: " + skipped.Count + ". Show details lists the reasons.";
                dialog.ExpandedContent = text.ToString();
                dialog.AddCommandLink(TaskDialogCommandLinkId.CommandLink1, "Select the skipped elements");
            }
            dialog.CommonButtons = TaskDialogCommonButtons.Close;
            return dialog.Show() == TaskDialogResult.CommandLink1;
        }
    }
}
