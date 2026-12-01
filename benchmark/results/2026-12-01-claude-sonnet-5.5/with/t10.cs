// Revit 2025 (.NET 8). Adds project shared parameter "Fire Rating Checked" (Yes/No)
// to Doors, group "Data" in Properties. Compiles against 2025 API only (ForgeTypeId API).
// Assumptions:
//  - Instance parameter (per door), not type. Change useInstance to false for a type parameter.
//  - Shared parameter file: the user's current file is not touched; a temporary file is used
//    and the original path is restored afterwards.
//  - Fixed GUID so the parameter is the same in every project (stable for schedules/tags).
//  - Yes/No is SpecTypeId.Boolean.YesNo. Group is GroupTypeId.Data.
//  - Existing project parameter with the same name is left alone (reported, not overwritten).
//  - Not run in Revit. Check: run on a copy, select a door, Properties > Data shows the
//    "Fire Rating Checked" check box; Ctrl+Z once removes the parameter.
using System;
using System.IO;
using Autodesk.Revit.Attributes;
using Autodesk.Revit.DB;
using Autodesk.Revit.UI;

namespace AV.FireRatingChecked
{
    [Transaction(TransactionMode.Manual)]
    public class AddFireRatingCheckedCommand : IExternalCommand
    {
        private const string ParamName = "Fire Rating Checked";
        private const string GroupName = "Fire";   // group name inside the temp shared parameter file
        // Fixed GUID (assumed; generate once and never change it).
        private static readonly Guid ParamGuid = new Guid("5b1c2e47-3d6a-4f0e-9a52-7c8d1e3f4a60");
        private const bool UseInstance = true;

        public Result Execute(ExternalCommandData commandData, ref string message, ElementSet elements)
        {
            UIApplication uiapp = commandData.Application;
            Document doc = uiapp.ActiveUIDocument?.Document;
            if (doc == null || doc.IsFamilyDocument)
            {
                TaskDialog.Show("Fire Rating Checked", "Open a project (not a family) and run the command again.");
                return Result.Cancelled;
            }

            Category doors = Category.GetCategory(doc, BuiltInCategory.OST_Doors);
            if (doors == null || !doors.AllowsBoundParameters)
            {
                TaskDialog.Show("Fire Rating Checked", "The Doors category cannot take project parameters in this model.");
                return Result.Failed;
            }

            // Already bound? Say so and stop; nothing is changed.
            if (IsAlreadyBound(doc, doors))
            {
                TaskDialog.Show("Fire Rating Checked",
                    "A project parameter named \"" + ParamName + "\" already exists on Doors. Nothing was changed.");
                return Result.Succeeded;
            }

            Application app = uiapp.Application;
            string originalFile = app.SharedParametersFilename;
            string tempFile = Path.Combine(Path.GetTempPath(), "AV_FireRating_" + Guid.NewGuid().ToString("N") + ".txt");
            bool kept = false;

            try
            {
                File.WriteAllText(tempFile, "");
                app.SharedParametersFilename = tempFile;
                DefinitionFile defFile = app.OpenSharedParameterFile();
                if (defFile == null)
                {
                    TaskDialog.Show("Fire Rating Checked", "Revit could not create the temporary shared parameter file. Nothing was changed.");
                    return Result.Failed;
                }

                DefinitionGroup group = defFile.Groups.Create(GroupName);
                var options = new ExternalDefinitionCreationOptions(ParamName, SpecTypeId.Boolean.YesNo)
                {
                    GUID = ParamGuid,
                    Visible = true,
                    UserModifiable = true
                };
                Definition def = group.Definitions.Create(options);

                var cats = app.Create.NewCategorySet();
                cats.Insert(doors);
                Binding binding = UseInstance
                    ? (Binding)app.Create.NewInstanceBinding(cats)
                    : app.Create.NewTypeBinding(cats);

                using (var t = new Transaction(doc, "Add Fire Rating Checked parameter"))
                {
                    t.Start();
                    // GroupTypeId.Data = "Data" group in Properties (Revit 2024+).
                    bool inserted = doc.ParameterBindings.Insert(def, binding, GroupTypeId.Data);
                    if (!inserted)
                    {
                        t.RollBack();
                        TaskDialog.Show("Fire Rating Checked", "Revit refused to add the parameter. Nothing was changed.");
                        return Result.Failed;
                    }
                    kept = t.Commit() == TransactionStatus.Committed;
                }
            }
            catch (Exception ex)
            {
                // Short message for the user; details stay in the Revit journal via message.
                message = ex.Message;
                TaskDialog.Show("Fire Rating Checked", "The parameter could not be added. Nothing was changed.");
                return Result.Failed;
            }
            finally
            {
                // Always restore the user's own shared parameter file path.
                try { app.SharedParametersFilename = originalFile; } catch { }
                try { if (File.Exists(tempFile)) File.Delete(tempFile); } catch { }
            }

            TaskDialog.Show("Fire Rating Checked",
                kept ? "Added \"" + ParamName + "\" (Yes/No) to Doors, Data group."
                     : "Revit did not keep the change. Nothing was added.");
            return kept ? Result.Succeeded : Result.Failed;
        }

        private static bool IsAlreadyBound(Document doc, Category doors)
        {
            DefinitionBindingMapIterator it = doc.ParameterBindings.ForwardIterator();
            while (it.MoveNext())
            {
                if (it.Key.Name != ParamName) continue;
                if (it.Current is ElementBinding eb && eb.Categories.Contains(doors)) return true;
            }
            return false;
        }
    }
}
