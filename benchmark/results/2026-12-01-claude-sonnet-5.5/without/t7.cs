// Assumptions: Revit 2024 API (.NET Framework 4.8), Transaction mode Manual.
// If the two walls are already joined, the command reports it instead of failing.
using System;
using System.Collections.Generic;
using Autodesk.Revit.Attributes;
using Autodesk.Revit.DB;
using Autodesk.Revit.UI;
using Autodesk.Revit.UI.Selection;

namespace AV.Commands
{
    [Transaction(TransactionMode.Manual)]
    public class JoinTwoWallsCommand : IExternalCommand
    {
        // Only walls can be picked.
        private class WallSelectionFilter : ISelectionFilter
        {
            public bool AllowElement(Element elem) => elem is Wall;
            public bool AllowReference(Reference reference, XYZ position) => false;
        }

        public Result Execute(ExternalCommandData commandData, ref string message, ElementSet elements)
        {
            UIDocument uidoc = commandData.Application.ActiveUIDocument;
            Document doc = uidoc.Document;

            try
            {
                var filter = new WallSelectionFilter();
                Reference r1 = uidoc.Selection.PickObject(ObjectType.Element, filter, "Pick the first wall");
                Reference r2 = uidoc.Selection.PickObject(ObjectType.Element, filter, "Pick the second wall");

                Element w1 = doc.GetElement(r1);
                Element w2 = doc.GetElement(r2);

                if (w1.Id == w2.Id)
                {
                    TaskDialog.Show("Join Walls", "Please pick two different walls.");
                    return Result.Cancelled;
                }

                if (JoinGeometryUtils.AreElementsJoined(doc, w1, w2))
                {
                    TaskDialog.Show("Join Walls", "These walls are already joined.");
                    return Result.Succeeded;
                }

                using (Transaction tx = new Transaction(doc, "Join wall geometry"))
                {
                    tx.Start();
                    try
                    {
                        // Throws if walls do not touch/overlap.
                        JoinGeometryUtils.JoinGeometry(doc, w1, w2);
                    }
                    catch (Autodesk.Revit.Exceptions.ArgumentException ex)
                    {
                        tx.RollBack();
                        message = "Walls could not be joined (they must touch or overlap): " + ex.Message;
                        return Result.Failed;
                    }
                    tx.Commit();
                }

                TaskDialog.Show("Join Walls", "Walls joined successfully.");
                return Result.Succeeded;
            }
            catch (Autodesk.Revit.Exceptions.OperationCanceledException)
            {
                // User pressed Esc.
                return Result.Cancelled;
            }
            catch (Exception ex)
            {
                message = ex.Message;
                return Result.Failed;
            }
        }
    }
}
