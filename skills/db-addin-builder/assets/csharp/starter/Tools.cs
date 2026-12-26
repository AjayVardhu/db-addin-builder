// Helpers shared by the commands: what to work on, what must be skipped, how to report.
using System.Collections.Generic;
using System.Text;
using Autodesk.Revit.DB;
using Autodesk.Revit.UI;
using Autodesk.Revit.UI.Selection;

namespace DbStarter
{
    public static class Tools
    {
        /// <summary>
        /// The ids to work on. With a selection: the selection (only the given category, when one is
        /// given). With no selection the user chooses: pick now, active view or whole model, each with
        /// its count. Whole model is offered only with a category. Returns null when the user backs out.
        /// scope says which one was used. Call this before the transaction starts (card 9).
        /// </summary>
        public static ICollection<ElementId> Targets(UIDocument uidoc, string title, out string scope,
                                                     BuiltInCategory? category = null, string noun = "element")
        {
            Document doc = uidoc.Document;
            ICollection<ElementId> selected = uidoc.Selection.GetElementIds();
            if (selected.Count > 0)
            {
                ICollection<ElementId> kept = category == null
                    ? selected
                    : new FilteredElementCollector(doc, selected).OfCategory(category.Value)
                          .WhereElementIsNotElementType().ToElementIds();
                int ignored = selected.Count - kept.Count;
                scope = ignored == 0 ? "selection" : "selection (" + ignored + " other element(s) ignored)";
                return kept;
            }

            ICollection<ElementId> inView = Collect(doc, uidoc.ActiveView.Id, category);
            ICollection<ElementId> inModel = category == null ? null : Collect(doc, null, category);

            var ask = new TaskDialog(title);
            ask.MainInstruction = "Nothing is selected.";
            ask.MainContent = "Choose what to work on.";
            ask.AddCommandLink(TaskDialogCommandLinkId.CommandLink1, "Pick elements now");
            ask.AddCommandLink(TaskDialogCommandLinkId.CommandLink2, "Active view (" + Count(inView.Count, noun) + ")");
            if (inModel != null)
                ask.AddCommandLink(TaskDialogCommandLinkId.CommandLink3, "Whole model (" + Count(inModel.Count, noun) + ")");
            ask.CommonButtons = TaskDialogCommonButtons.Cancel;

            scope = null;
            switch (ask.Show())
            {
                case TaskDialogResult.CommandLink1:
                    try
                    {
                        IList<Reference> picked = uidoc.Selection.PickObjects(
                            ObjectType.Element, "Select elements, then click Finish (Esc to cancel)");
                        var ids = new List<ElementId>();
                        foreach (Reference reference in picked) ids.Add(reference.ElementId);
                        if (ids.Count == 0) return null;
                        scope = "picked elements";
                        return category == null
                            ? ids
                            : new FilteredElementCollector(doc, ids).OfCategory(category.Value)
                                  .WhereElementIsNotElementType().ToElementIds();
                    }
                    catch (Autodesk.Revit.Exceptions.OperationCanceledException)
                    {
                        return null;        // Esc is a normal answer
                    }
                case TaskDialogResult.CommandLink2:
                    scope = "active view";
                    return inView;
                case TaskDialogResult.CommandLink3:
                    scope = "whole model";
                    return inModel;
                default:
                    return null;
            }
        }

        private static ICollection<ElementId> Collect(Document doc, ElementId viewId, BuiltInCategory? category)
        {
            FilteredElementCollector collector = viewId == null
                ? new FilteredElementCollector(doc)
                : new FilteredElementCollector(doc, viewId);
            if (category != null) collector.OfCategory(category.Value);
            return collector.WhereElementIsNotElementType().ToElementIds();
        }

        /// <summary>1 -> "1 door", 42 -> "42 doors".</summary>
        public static string Count(int count, string noun)
        {
            return count + " " + noun + (count == 1 ? "" : "s");
        }

        /// <summary>Why a workshared element cannot be edited now, or null if it can.</summary>
        public static string WorksharingReason(Document doc, ElementId id)
        {
            if (!doc.IsWorkshared) return null;

            string owner;
            if (WorksharingUtils.GetCheckoutStatus(doc, id, out owner) == CheckoutStatus.OwnedByOtherUser)
                return "Owned by " + owner;

            return StaleReason(doc, id);
        }

        /// <summary>Why a workshared element is out of date, or null. Ask again after borrowing: only then has
        /// Revit fetched the state from central, and writing to a stale element makes it refuse the whole commit.</summary>
        public static string StaleReason(Document doc, ElementId id)
        {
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
