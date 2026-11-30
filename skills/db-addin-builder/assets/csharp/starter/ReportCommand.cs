// A command that only reads. Start here: it cannot change the model.
// What it does: lists doors whose Mark is empty and offers to select them.
using System.Collections.Generic;
using Autodesk.Revit.Attributes;
using Autodesk.Revit.DB;
using Autodesk.Revit.UI;

namespace DbStarter
{
    // Manual, with no transaction opened: this command reads only. (ReadOnly mode is stricter than
    // needed and has not been tried with picking or selecting by this project.)
    [Transaction(TransactionMode.Manual)]
    public class ReportCommand : IExternalCommand
    {
        private const string Title = "Doors Without Mark";

        public Result Execute(ExternalCommandData commandData, ref string message, ElementSet elements)
        {
            UIDocument uidoc = commandData.Application.ActiveUIDocument;
            Document doc = uidoc.Document;

            // The selection if there is one; otherwise the user chooses: pick now, active view or whole model.
            string scope;
            ICollection<ElementId> doors = Tools.Targets(uidoc, Title, out scope, BuiltInCategory.OST_Doors, "door");
            if (doors == null) return Result.Cancelled;

            int checkedCount = 0;
            var empty = new List<ElementId>();
            foreach (ElementId id in doors)
            {
                Element door = doc.GetElement(id);
                checkedCount++;
                Parameter mark = door.get_Parameter(BuiltInParameter.ALL_MODEL_MARK);   // works in any Revit language
                if (mark == null || string.IsNullOrEmpty(mark.AsString())) empty.Add(door.Id);
            }

            var dialog = new TaskDialog(Title);
            dialog.MainInstruction = "Checked: " + checkedCount + " (" + scope + ")   Empty Mark: " + empty.Count;
            dialog.MainContent = empty.Count == 0 ? "Nothing to fix. The model was not changed."
                                                  : "Select them in Revit? The model is not changed.";
            dialog.CommonButtons = empty.Count == 0
                ? TaskDialogCommonButtons.Close
                : TaskDialogCommonButtons.Yes | TaskDialogCommonButtons.No;
            if (dialog.Show() == TaskDialogResult.Yes) uidoc.Selection.SetElementIds(empty);

            return Result.Succeeded;
        }
    }
}
