// File: RenumberDoorsLeftToRight.cs
//
// Renumbers the Mark of every door visible in the active view, 1..N, ordered left to right.
//
// Assumptions (nobody was available to ask):
//  - Revit 2024 or later (uses ElementId.Value; on 2023 or older replace it with IntegerValue).
//  - "Left to right" means left to right AS SEEN ON SCREEN in the active view, i.e. along
//    View.RightDirection. This works for plans, RCPs, elevations, sections and 3D views,
//    and also for rotated/cropped plans.
//  - Doors at the same horizontal position (within ~3 mm) are ordered top to bottom on screen,
//    then by ElementId so the result is repeatable.
//  - "Doors in the active view" = door instances of the host model visible in that view
//    (doors in linked models are not touched; hidden doors are skipped).
//  - Marks are written as plain "1", "2", ... with no prefix or zero padding.
//  - Doors outside the view keep their Mark. If one of them already uses a number in 1..N,
//    Revit raises its normal "duplicate Mark" warning; the command also reports the count
//    up front in its summary rather than silently changing doors the user did not ask about.

using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using Autodesk.Revit.Attributes;
using Autodesk.Revit.DB;
using Autodesk.Revit.UI;

namespace AV.Commands
{
    [Transaction(TransactionMode.Manual)]
    [Regeneration(RegenerationOption.Manual)]
    public class RenumberDoorsLeftToRight : IExternalCommand
    {
        // Positions closer than this (in feet, ~3 mm) count as the same column.
        private const double PositionTolerance = 0.01;

        public Result Execute(ExternalCommandData commandData, ref string message, ElementSet elements)
        {
            UIDocument uidoc = commandData.Application.ActiveUIDocument;
            if (uidoc == null)
            {
                message = "No active document.";
                return Result.Failed;
            }

            Document doc = uidoc.Document;
            View view = doc.ActiveView;

            if (doc.IsReadOnly)
            {
                message = "The document is read-only.";
                return Result.Failed;
            }

            if (!IsSupportedView(view))
            {
                message = "Open a plan, elevation, section or 3D view and run the command again.";
                return Result.Failed;
            }

            XYZ right = view.RightDirection;
            XYZ up = view.UpDirection;

            // Doors visible in the active view.
            List<FamilyInstance> doors = new FilteredElementCollector(doc, view.Id)
                .OfCategory(BuiltInCategory.OST_Doors)
                .OfClass(typeof(FamilyInstance))
                .WhereElementIsNotElementType()
                .Cast<FamilyInstance>()
                .ToList();

            if (doors.Count == 0)
            {
                TaskDialog.Show("Renumber Doors", "There are no doors in the active view.");
                return Result.Cancelled;
            }

            var sortable = new List<DoorEntry>();
            var skipped = new List<ElementId>();

            foreach (FamilyInstance door in doors)
            {
                Parameter mark = door.get_Parameter(BuiltInParameter.ALL_MODEL_MARK);
                XYZ point = GetReferencePoint(door, view);

                if (mark == null || mark.IsReadOnly || point == null)
                {
                    skipped.Add(door.Id);
                    continue;
                }

                sortable.Add(new DoorEntry
                {
                    Door = door,
                    Mark = mark,
                    // Snap to the tolerance grid so doors stacked in one column sort together.
                    Horizontal = Math.Round(point.DotProduct(right) / PositionTolerance),
                    Vertical = point.DotProduct(up)
                });
            }

            if (sortable.Count == 0)
            {
                message = "None of the doors in the active view has a writable Mark.";
                return Result.Failed;
            }

            List<DoorEntry> ordered = sortable
                .OrderBy(d => d.Horizontal)              // left to right
                .ThenByDescending(d => d.Vertical)       // top to bottom on screen
                .ThenBy(d => d.Door.Id.Value)            // stable, repeatable
                .ToList();

            int clashes = CountClashesOutsideSet(doc, ordered);

            using (var tx = new Transaction(doc, "Renumber Door Marks"))
            {
                tx.Start();

                // Duplicate-Mark warnings are evaluated at commit, so temporary duplicates
                // inside the set while renumbering do not matter.
                for (int i = 0; i < ordered.Count; i++)
                {
                    ordered[i].Mark.Set((i + 1).ToString(CultureInfo.InvariantCulture));
                }

                if (tx.Commit() != TransactionStatus.Committed)
                {
                    message = "The renumbering was not committed.";
                    return Result.Failed;
                }
            }

            string summary = string.Format(
                "Renumbered {0} door(s) in '{1}' from 1 to {0}, left to right.",
                ordered.Count, view.Name);

            if (skipped.Count > 0)
            {
                summary += string.Format(
                    "\n\nSkipped {0} door(s) with a read-only Mark or no location. IDs: {1}",
                    skipped.Count,
                    string.Join(", ", skipped.Select(id => id.Value.ToString(CultureInfo.InvariantCulture))));
            }

            if (clashes > 0)
            {
                summary += string.Format(
                    "\n\n{0} door(s) outside this view already use a Mark between 1 and {1}, " +
                    "so the model now has duplicate door Marks. Those doors were not changed.",
                    clashes, ordered.Count);
            }

            TaskDialog.Show("Renumber Doors", summary);
            return Result.Succeeded;
        }

        private static bool IsSupportedView(View view)
        {
            if (view == null || view.IsTemplate)
                return false;

            switch (view.ViewType)
            {
                case ViewType.FloorPlan:
                case ViewType.CeilingPlan:
                case ViewType.AreaPlan:
                case ViewType.EngineeringPlan:
                case ViewType.Elevation:
                case ViewType.Section:
                case ViewType.Detail:
                case ViewType.ThreeD:
                    return true;
                default:
                    return false;
            }
        }

        // Insertion point of the door; falls back to the bounding-box centre
        // (e.g. curtain-wall doors, which have no LocationPoint).
        private static XYZ GetReferencePoint(FamilyInstance door, View view)
        {
            var locationPoint = door.Location as LocationPoint;
            if (locationPoint != null)
                return locationPoint.Point;

            BoundingBoxXYZ box = door.get_BoundingBox(view) ?? door.get_BoundingBox(null);
            if (box == null)
                return null;

            return (box.Min + box.Max) * 0.5;
        }

        // Doors NOT being renumbered whose current Mark is one of the numbers about to be assigned.
        private static int CountClashesOutsideSet(Document doc, List<DoorEntry> ordered)
        {
            var renumberedIds = new HashSet<ElementId>(ordered.Select(d => d.Door.Id));

            var newMarks = new HashSet<string>(
                Enumerable.Range(1, ordered.Count)
                          .Select(n => n.ToString(CultureInfo.InvariantCulture)));

            return new FilteredElementCollector(doc)
                .OfCategory(BuiltInCategory.OST_Doors)
                .OfClass(typeof(FamilyInstance))
                .WhereElementIsNotElementType()
                .Where(e => !renumberedIds.Contains(e.Id))
                .Select(e => e.get_Parameter(BuiltInParameter.ALL_MODEL_MARK))
                .Count(p => p != null && p.HasValue && newMarks.Contains((p.AsString() ?? string.Empty).Trim()));
        }

        private class DoorEntry
        {
            public FamilyInstance Door;
            public Parameter Mark;
            public double Horizontal;
            public double Vertical;
        }
    }
}
