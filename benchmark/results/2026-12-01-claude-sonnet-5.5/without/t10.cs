// Revit 2025 add-in (.NET 8, RevitAPI.dll / RevitAPIUI.dll referenced).
// Assumptions:
//  - Instance parameter (value per door). Change to TypeBinding for a type parameter.
//  - If no shared parameter file is configured, a new one is created next to the user's temp folder.
//  - Parameter GUID is fixed so it is stable across projects.
//  - Register via a .addin manifest pointing to this assembly and class FireRatingCheckedCommand.
using System;
using System.IO;
using Autodesk.Revit.Attributes;
using Autodesk.Revit.DB;
using Autodesk.Revit.UI;

namespace FireRatingAddin
{
    [Transaction(TransactionMode.Manual)]
    public class FireRatingCheckedCommand : IExternalCommand
    {
        private const string ParamName = "Fire Rating Checked";
        private const string GroupName = "Fire Safety"; // group inside the shared parameter file (not the palette group)
        private static readonly Guid ParamGuid = new Guid("6f1c2a54-8b0e-4f6e-9d35-2b7a1c9e4d10");

        public Result Execute(ExternalCommandData commandData, ref string message, ElementSet elements)
        {
            UIApplication uiApp = commandData.Application;
            Document doc = uiApp.ActiveUIDocument.Document;
            Autodesk.Revit.ApplicationServices.Application app = uiApp.Application;

            string originalSpFile = app.SharedParametersFilename;
            string tempSpFile = null;

            try
            {
                // Skip if already bound.
                if (IsAlreadyBound(doc))
                {
                    TaskDialog.Show("Fire Rating Checked", "Parameter already exists in this project.");
                    return Result.Succeeded;
                }

                // Ensure a shared parameter file is available.
                DefinitionFile defFile = null;
                if (!string.IsNullOrEmpty(originalSpFile) && File.Exists(originalSpFile))
                {
                    defFile = app.OpenSharedParameterFile();
                }
                if (defFile == null)
                {
                    tempSpFile = Path.Combine(Path.GetTempPath(), "FireRatingShared_" + Guid.NewGuid().ToString("N") + ".txt");
                    File.WriteAllText(tempSpFile, string.Empty);
                    app.SharedParametersFilename = tempSpFile;
                    defFile = app.OpenSharedParameterFile();
                }

                // Find or create the definition.
                DefinitionGroup group = defFile.Groups.get_Item(GroupName) ?? defFile.Groups.Create(GroupName);
                Definition def = group.Definitions.get_Item(ParamName);
                if (def == null)
                {
                    // Revit 2022+ API: SpecTypeId.Boolean.YesNo is the Yes/No data type.
                    var options = new ExternalDefinitionCreationOptions(ParamName, SpecTypeId.Boolean.YesNo)
                    {
                        GUID = ParamGuid,
                        UserModifiable = true,
                        Visible = true,
                        Description = "Set to Yes once the fire rating has been verified."
                    };
                    def = group.Definitions.Create(options);
                }

                // Bind to the Doors category.
                CategorySet cats = app.Create.NewCategorySet();
                Category doors = Category.GetCategory(doc, BuiltInCategory.OST_Doors);
                cats.Insert(doors);
                InstanceBinding binding = app.Create.NewInstanceBinding(cats);

                using (Transaction t = new Transaction(doc, "Add Fire Rating Checked parameter"))
                {
                    t.Start();
                    // GroupTypeId.Data = "Data" group in the Properties palette (Revit 2024+ ForgeTypeId API).
                    bool ok = doc.ParameterBindings.Insert(def, binding, GroupTypeId.Data);
                    if (!ok)
                    {
                        // Already bound under another binding; re-insert to update.
                        ok = doc.ParameterBindings.ReInsert(def, binding, GroupTypeId.Data);
                    }
                    if (!ok)
                    {
                        t.RollBack();
                        message = "Could not bind the parameter to the Doors category.";
                        return Result.Failed;
                    }
                    t.Commit();
                }

                TaskDialog.Show("Fire Rating Checked", "Parameter added to Doors (Data group).");
                return Result.Succeeded;
            }
            catch (Exception ex)
            {
                message = ex.Message;
                return Result.Failed;
            }
            finally
            {
                // Restore the user's shared parameter file setting and clean up the temp file.
                try
                {
                    if (tempSpFile != null)
                    {
                        app.SharedParametersFilename = originalSpFile ?? string.Empty;
                        if (File.Exists(tempSpFile)) File.Delete(tempSpFile);
                    }
                }
                catch { /* best effort */ }
            }
        }

        private static bool IsAlreadyBound(Document doc)
        {
            DefinitionBindingMapIterator it = doc.ParameterBindings.ForwardIterator();
            while (it.MoveNext())
            {
                if (it.Key.Name == ParamName) return true;
            }
            return false;
        }
    }
}
