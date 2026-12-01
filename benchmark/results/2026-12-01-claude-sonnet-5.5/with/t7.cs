// JoinWallsCommand: pick two walls, then join their geometry (Modify > Join).
// Target line (all ASSUMED, nothing was supplied):
//   - C# add-in, Revit 2021-2027 (JoinGeometryUtils exists in all of these), no window.
//   - Writes to the model: exactly the two picked walls, scope = the two picks.
//   - Workshared models may be used, so ownership is checked and borrowed before writing.
// Verified: read by the db-addin-builder rules only. Not compiled, not run in Revit.
using System;
using System.Collections.Generic;
using System.Linq;
using Autodesk.Revit.Attributes;
using Autodesk.Revit.DB;
using Autodesk.Revit.UI;
using Autodesk.Revit.UI.Selection;

namespace AV.JoinWalls
{
    [Transaction(TransactionMode.Manual)]
    public class JoinWallsCommand : IExternalCommand
    {
        public Result Execute(ExternalCommandData commandData, ref string message, ElementSet elements)
        {
            UIDocument uidoc = commandData.Application.ActiveUIDocument;
            if (uidoc == null)
            {
                TaskDialog.Show("Join walls", "Open a project first. Nothing was changed.");
                return Result.Cancelled;
            }
            Document doc = uidoc.Document;
            if (doc.IsFamilyDocument)
            {
                TaskDialog.Show("Join walls", "This command works in a project, not in the family editor. Nothing was changed.");
                return Result.Cancelled;
            }

            // --- 1. Picks first, before any transaction. Esc is a normal answer. ---
            // Use the current selection when it is exactly two walls (rule 5), otherwise ask.
            ElementId idA = ElementId.InvalidElementId;
            ElementId idB = ElementId.InvalidElementId;

            List<ElementId> selectedWalls = uidoc.Selection.GetElementIds()
                .Where(id => doc.GetElement(id) is Wall).ToList();
            if (selectedWalls.Count == 2 && uidoc.Selection.GetElementIds().Count == 2)
            {
                idA = selectedWalls[0];
                idB = selectedWalls[1];
            }
            else
            {
                try
                {
                    var filter = new WallPickFilter();
                    Reference r1 = uidoc.Selection.PickObject(ObjectType.Element, filter,
                        "Pick the first wall (Esc to cancel)");
                    Reference r2 = uidoc.Selection.PickObject(ObjectType.Element, filter,
                        "Pick the second wall (Esc to cancel)");
                    idA = r1.ElementId;
                    idB = r2.ElementId;
                }
                catch (Autodesk.Revit.Exceptions.OperationCanceledException)
                {
                    return Result.Cancelled; // Esc: stop quietly, nothing was written
                }
            }

            if (idA == idB)
            {
                TaskDialog.Show("Join walls", "The same wall was picked twice. Pick two different walls. Nothing was changed.");
                return Result.Cancelled;
            }

            // --- 2. Validate (read only) ---
            Element wallA = doc.GetElement(idA);
            Element wallB = doc.GetElement(idB);
            if (wallA == null || wallB == null)
            {
                TaskDialog.Show("Join walls", "One of the walls could not be found. Nothing was changed.");
                return Result.Cancelled;
            }
            string nameA = Describe(wallA);
            string nameB = Describe(wallB);

            // ASSUMED: elements in a link are not selectable by PickObject(Element) with this filter, so no link handling.
            if (JoinGeometryUtils.AreElementsJoined(doc, wallA, wallB))
            {
                TaskDialog.Show("Join walls", nameA + " and " + nameB + " are already joined. Nothing was changed.");
                return Result.Succeeded;
            }

            // Worksharing: skip (and report) walls owned by someone else, then borrow before writing.
            var skipped = new List<string>();
            var targets = new List<ElementId> { idA, idB };
            if (doc.IsWorkshared)
            {
                foreach (ElementId id in targets.ToList())
                {
                    string owner;
                    CheckoutStatus status = WorksharingUtils.GetCheckoutStatus(doc, id, out owner);
                    if (status == CheckoutStatus.OwnedByOtherUser)
                    {
                        skipped.Add(Describe(doc.GetElement(id)) + ": owned by " + owner);
                        continue;
                    }
                    ModelUpdatesStatus upd = WorksharingUtils.GetModelUpdatesStatus(doc, id);
                    if (upd == ModelUpdatesStatus.UpdatedInCentral || upd == ModelUpdatesStatus.DeletedInCentral)
                        skipped.Add(Describe(doc.GetElement(id)) + ": changed in central, Reload Latest first");
                }

                if (skipped.Count == 0)
                {
                    try
                    {
                        ICollection<ElementId> borrowed = WorksharingUtils.CheckoutElements(doc, targets);
                        var owned = new HashSet<ElementId>(borrowed);
                        foreach (ElementId id in targets)
                            if (!owned.Contains(id))
                                skipped.Add(Describe(doc.GetElement(id)) + ": could not be borrowed, another user took it");
                    }
                    catch (Autodesk.Revit.Exceptions.InvalidOperationException)
                    {
                        TaskDialog.Show("Join walls", "The central model could not be reached. Nothing was changed.");
                        return Result.Failed;
                    }
                }
            }

            if (skipped.Count > 0)
            {
                TaskDialog.Show("Join walls",
                    "The walls cannot be joined. Nothing was changed.\n\n" + string.Join("\n", skipped));
                return Result.Cancelled;
            }

            // --- 3. One transaction, one undo entry ---
            bool kept = false;
            string failure = null;
            using (var t = new Transaction(doc, "Join walls"))
            {
                t.Start();
                // Handle warnings so one problem does not open a dialog in the middle of the run.
                FailureHandlingOptions fho = t.GetFailureHandlingOptions();
                fho.SetFailuresPreprocessor(new JoinWarningSwallower());
                t.SetFailureHandlingOptions(fho);
                try
                {
                    JoinGeometryUtils.JoinGeometry(doc, wallA, wallB);
                    kept = t.Commit() == TransactionStatus.Committed;
                }
                catch (Autodesk.Revit.Exceptions.ArgumentException)
                {
                    // Documented: the elements cannot be joined (not valid for joining).
                    failure = "Revit says these two elements cannot be joined.";
                }
                catch (Autodesk.Revit.Exceptions.InvalidOperationException)
                {
                    // Documented: the elements do not touch / cannot be joined.
                    failure = "The walls do not touch each other, so they cannot be joined. Move them together first.";
                }
                finally
                {
                    if (t.HasStarted() && !t.HasEnded())
                        t.RollBack();
                }
            }

            // --- 4. Result ---
            if (kept)
            {
                // Tell the user which wall cuts which (Revit decides the order from the wall types).
                string cutter = "";
                try
                {
                    bool aCuts = JoinGeometryUtils.IsCuttingElementInJoin(doc, wallA, wallB);
                    cutter = "\n" + (aCuts ? nameA : nameB) + " cuts the other.";
                }
                catch (Autodesk.Revit.Exceptions.ArgumentException) { }

                TaskDialog.Show("Join walls", "Joined " + nameA + " and " + nameB + "." + cutter
                    + "\nTo reverse it, press Ctrl+Z once.");
                return Result.Succeeded;
            }

            TaskDialog.Show("Join walls", (failure ?? "Revit did not keep the change.") + "\nNothing was changed.");
            return Result.Cancelled; // nothing was kept, so Cancelled loses nothing
        }

        private static string Describe(Element e)
        {
            // Type name is shown as-is (the user's own name); id helps to find the wall.
            return "wall \"" + e.Name + "\" (Id " + IdText(e.Id) + ")";
        }

        // One helper for the ElementId change in Revit 2024+ (IntegerValue became Value).
        private static string IdText(ElementId id)
        {
#if REVIT2024_OR_GREATER
            return id.Value.ToString();
#else
            return id.IntegerValue.ToString();
#endif
            // ASSUMED: the project defines REVIT2024_OR_GREATER for 2024+ builds (see references/versions.md).
        }
    }

    /// <summary>Only walls highlight and can be clicked.</summary>
    public class WallPickFilter : ISelectionFilter
    {
        public bool AllowElement(Element element) { return element is Wall; }
        public bool AllowReference(Reference reference, XYZ position) { return false; }
    }

    /// <summary>Removes warnings raised by the join; errors still roll the transaction back.</summary>
    public class JoinWarningSwallower : IFailuresPreprocessor
    {
        public FailureProcessingResult PreprocessFailures(FailuresAccessor failuresAccessor)
        {
            foreach (FailureMessageAccessor f in failuresAccessor.GetFailureMessages())
                if (f.GetSeverity() == FailureSeverity.Warning)
                    failuresAccessor.DeleteWarning(f);
            return FailureProcessingResult.Continue;
        }
    }
}
