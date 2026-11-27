// File: SetWallMarkToTypeNameCommand.cs
//
// Revit external command: sets the Mark of every wall in the model to its wall type name.
//
// Assumptions (nobody was available to ask):
// - "Every wall in the model" means every Wall instance in the active document: basic,
//   curtain and stacked walls, including the member walls of stacked walls. In-place
//   (model-in-place) walls are FamilyInstances, not Walls, and are not touched. Walls in
//   linked models are not touched.
// - Existing Mark values are overwritten without asking.
// - Many walls share a type, so Revit would raise its "duplicate Mark values" warning.
//   That is the expected result of this command, so that one warning is suppressed;
//   every other warning or error is left to Revit's normal handling.
// - In a workshared model, walls checked out by another user are skipped and counted
//   rather than failing the whole run.
// - References: RevitAPI.dll, RevitAPIUI.dll. No version-specific API is used
//   (no ElementId.IntegerValue / Value), so this compiles for Revit 2020 through 2026.

using System;
using System.Collections.Generic;
using System.Linq;
using Autodesk.Revit.Attributes;
using Autodesk.Revit.DB;
using Autodesk.Revit.UI;

namespace AV.WallTools
{
    [Transaction(TransactionMode.Manual)]
    [Regeneration(RegenerationOption.Manual)]
    public class SetWallMarkToTypeNameCommand : IExternalCommand
    {
        private const string Title = "Wall Mark = Type Name";

        public Result Execute(ExternalCommandData commandData, ref string message, ElementSet elements)
        {
            UIDocument uiDoc = commandData.Application.ActiveUIDocument;
            if (uiDoc == null)
            {
                message = "Open a project before running this command.";
                return Result.Failed;
            }

            Document doc = uiDoc.Document;

            if (doc.IsFamilyDocument)
            {
                message = "This command works in project documents only.";
                return Result.Failed;
            }

            if (doc.IsReadOnly)
            {
                message = "The document is read-only, so wall marks cannot be changed.";
                return Result.Failed;
            }

            List<Wall> walls = new FilteredElementCollector(doc)
                .OfClass(typeof(Wall))
                .WhereElementIsNotElementType()
                .Cast<Wall>()
                .ToList();

            if (walls.Count == 0)
            {
                TaskDialog.Show(Title, "There are no walls in this model.");
                return Result.Succeeded;
            }

            int updated = 0;
            int alreadyCorrect = 0;
            int ownedByOthers = 0;
            int readOnly = 0;
            int failed = 0;

            // Type names are looked up once per type, not once per wall.
            var typeNames = new Dictionary<ElementId, string>();

            try
            {
                using (var tx = new Transaction(doc, "Set Wall Mark to Type Name"))
                {
                    tx.Start();

                    FailureHandlingOptions options = tx.GetFailureHandlingOptions();
                    options.SetFailuresPreprocessor(new DuplicateMarkWarningSwallower());
                    tx.SetFailureHandlingOptions(options);

                    foreach (Wall wall in walls)
                    {
                        Parameter mark = wall.get_Parameter(BuiltInParameter.ALL_MODEL_MARK);
                        if (mark == null || mark.IsReadOnly)
                        {
                            readOnly++;
                            continue;
                        }

                        string typeName = GetTypeName(doc, wall, typeNames);
                        if (typeName == null)
                        {
                            failed++;
                            continue;
                        }

                        if (string.Equals(mark.AsString() ?? string.Empty, typeName, StringComparison.Ordinal))
                        {
                            alreadyCorrect++;
                            continue;
                        }

                        if (doc.IsWorkshared &&
                            WorksharingUtils.GetCheckoutStatus(doc, wall.Id) == CheckoutStatus.OwnedByOtherUser)
                        {
                            ownedByOthers++;
                            continue;
                        }

                        try
                        {
                            if (mark.Set(typeName))
                                updated++;
                            else
                                failed++;
                        }
                        catch (Autodesk.Revit.Exceptions.ApplicationException)
                        {
                            // One wall that refuses the edit must not stop the rest.
                            failed++;
                        }
                    }

                    if (updated == 0)
                    {
                        // Nothing changed: do not leave an empty entry in the undo list.
                        tx.RollBack();
                    }
                    else if (tx.Commit() != TransactionStatus.Committed)
                    {
                        message = "Revit did not commit the changes, so no wall marks were changed.";
                        return Result.Failed;
                    }
                }
            }
            catch (Exception ex)
            {
                // The using block has already rolled the transaction back.
                message = "Wall marks were not changed: " + ex.Message;
                return Result.Failed;
            }

            var summary = new List<string>
            {
                "Walls found: " + walls.Count,
                "Marks updated: " + updated,
                "Already correct: " + alreadyCorrect
            };
            if (ownedByOthers > 0) summary.Add("Skipped, checked out by another user: " + ownedByOthers);
            if (readOnly > 0) summary.Add("Skipped, Mark is read-only: " + readOnly);
            if (failed > 0) summary.Add("Could not be set: " + failed);

            TaskDialog.Show(Title, string.Join(Environment.NewLine, summary));
            return Result.Succeeded;
        }

        private static string GetTypeName(Document doc, Wall wall, Dictionary<ElementId, string> cache)
        {
            ElementId typeId = wall.GetTypeId();
            if (typeId == null || typeId == ElementId.InvalidElementId)
                return null;

            string name;
            if (!cache.TryGetValue(typeId, out name))
            {
                Element type = doc.GetElement(typeId);
                name = type == null ? null : type.Name;
                cache[typeId] = name;
            }
            return name;
        }

        /// <summary>
        /// Removes only the "duplicate Mark values" warning, which this command causes on purpose.
        /// </summary>
        private class DuplicateMarkWarningSwallower : IFailuresPreprocessor
        {
            public FailureProcessingResult PreprocessFailures(FailuresAccessor failuresAccessor)
            {
                foreach (FailureMessageAccessor failure in failuresAccessor.GetFailureMessages())
                {
                    if (failure.GetSeverity() == FailureSeverity.Warning &&
                        failure.GetFailureDefinitionId() == BuiltInFailures.GeneralFailures.DuplicateValue)
                    {
                        failuresAccessor.DeleteWarning(failure);
                    }
                }
                return FailureProcessingResult.Continue;
            }
        }
    }
}
