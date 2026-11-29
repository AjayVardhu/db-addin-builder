// A command that asks the user to pick in Revit. Esc is a normal answer, not an error (card 9).
using Autodesk.Revit.Attributes;
using Autodesk.Revit.DB;
using Autodesk.Revit.UI;

namespace DbStarter
{
    public class WallPickFilter : Autodesk.Revit.UI.Selection.ISelectionFilter
    {
        public bool AllowElement(Element element) { return element is Wall; }
        public bool AllowReference(Reference reference, XYZ position) { return false; }
    }

    // Manual, with no transaction opened: this command reads only. (ReadOnly mode is stricter than
    // needed and has not been tried with picking or selecting by this project.)
    [Transaction(TransactionMode.Manual)]
    public class PickCommand : IExternalCommand
    {
        private const string Title = "Pick Wall";

        public Result Execute(ExternalCommandData commandData, ref string message, ElementSet elements)
        {
            UIDocument uidoc = commandData.Application.ActiveUIDocument;
            Document doc = uidoc.Document;

            Reference picked;
            try
            {
                picked = uidoc.Selection.PickObject(
                    Autodesk.Revit.UI.Selection.ObjectType.Element,
                    new WallPickFilter(),                       // only walls can be clicked
                    "Pick a wall (Esc to cancel)");             // shown in Revit's status bar
            }
            catch (Autodesk.Revit.Exceptions.OperationCanceledException)
            {
                return Result.Cancelled;                        // Esc: stop quietly
            }

            Element wall = doc.GetElement(picked);
            Parameter length = wall.get_Parameter(BuiltInParameter.CURVE_ELEM_LENGTH);
            string shown = length == null
                ? "This wall has no length."
                // Revit formats the value exactly as the project shows lengths; never show internal feet.
                : "Length: " + UnitFormatUtils.Format(doc.GetUnits(), SpecTypeId.Length, length.AsDouble(), false);

            var dialog = new TaskDialog(Title);
            dialog.MainInstruction = wall.Name;
            dialog.MainContent = shown + "\nThe model was not changed.";
            dialog.Show();
            return Result.Succeeded;
        }
    }
}
