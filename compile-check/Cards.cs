// The C# patterns from the rule cards, gathered so they can be compiled against
// each Revit year's API. Keep this file in step with skills/db-addin-builder/references.
// Build constants: PRE2022 = Revit 2021. PRE2024 = Revit 2021, 2022, 2023.

using System;
using System.Collections.Generic;
using Autodesk.Revit.Attributes;
using Autodesk.Revit.DB;
using Autodesk.Revit.UI;

namespace Db.CompileCheck
{
    // ---- Card 7: the one place where years differ ---------------------------
    public static class Compat
    {
        public static long IdValue(this ElementId id)
        {
#if PRE2024
            return id.IntegerValue;
#else
            return id.Value;
#endif
        }

        public static ElementId ToElementId(long number)
        {
#if PRE2024
            return new ElementId((int)number);
#else
            return new ElementId(number);
#endif
        }

        public static bool IsDarkTheme()
        {
#if PRE2024
            return false;
#else
            return UIThemeManager.CurrentTheme == UITheme.Dark;
#endif
        }
    }

    // ---- Card 1: modeless work goes through an external event ---------------
    public class ApplyHandler : IExternalEventHandler
    {
        public Action<UIApplication> Work { get; set; }

        public void Execute(UIApplication app)
        {
            try { Work?.Invoke(app); }
            catch (Exception ex) { TaskDialog.Show("db.", ex.Message); }
            finally { Work = null; }
        }

        public string GetName() { return "db. apply handler"; }
    }

    [Transaction(TransactionMode.Manual)]
    public class ModelessCommand : IExternalCommand
    {
        public Result Execute(ExternalCommandData commandData, ref string message, ElementSet elements)
        {
            var handler = new ApplyHandler();
            ExternalEvent exEvent = ExternalEvent.Create(handler);
            IntPtr owner = commandData.Application.MainWindowHandle;

            ElementId id = ElementId.InvalidElementId;
            string mark = "A1";
            handler.Work = app =>
            {
                Document doc = app.ActiveUIDocument.Document;
                Element el = doc.GetElement(id);
                if (el == null) return;
                using (var t = new Transaction(doc, "Set Mark"))
                {
                    t.Start();
                    Parameter p = el.get_Parameter(BuiltInParameter.ALL_MODEL_MARK);
                    if (p != null) p.Set(mark);
                    if (t.Commit() != TransactionStatus.Committed) return;
                }
            };
            exEvent.Raise();
            exEvent.Dispose();
            return owner == IntPtr.Zero ? Result.Failed : Result.Succeeded;
        }
    }

    // ---- Card 2: one action, one undo ---------------------------------------
    public static class Transactions
    {
        public static bool RenumberDoors(Document doc, IList<Element> doors)
        {
            int next = 1;
            using (var t = new Transaction(doc, "Renumber doors"))
            {
                t.Start();
                foreach (Element door in doors)
                {
                    Parameter p = door.get_Parameter(BuiltInParameter.ALL_MODEL_MARK);
                    if (p != null && !p.IsReadOnly) p.Set((next++).ToString());
                }
                return t.Commit() == TransactionStatus.Committed;
            }
        }

        static bool Step(Document doc, string name)
        {
            using (var t = new Transaction(doc, name))
            {
                t.Start();
                return t.Commit() == TransactionStatus.Committed;
            }
        }

        public static bool PlaceThenTag(Document doc)
        {
            using (var tg = new TransactionGroup(doc, "Place and tag rooms"))
            {
                tg.Start();
                bool kept = false;
                try
                {
                    if (Step(doc, "Place") && Step(doc, "Tag"))
                        kept = tg.Assimilate() == TransactionStatus.Committed;
                }
                finally
                {
                    if (!kept && tg.HasStarted() && !tg.HasEnded())
                        tg.RollBack();
                }
                return kept;
            }
        }
    }

    // ---- Card 3: project units ----------------------------------------------
    public static class ProjectUnits
    {
        public static double ToInternal(Document doc, double userValue)
        {
            ForgeTypeId lengthUnit = doc.GetUnits().GetFormatOptions(SpecTypeId.Length).GetUnitTypeId();
            return UnitUtils.ConvertToInternalUnits(userValue, lengthUnit);
        }

        public static double FromInternal(Document doc, double internalFeet)
        {
            ForgeTypeId lengthUnit = doc.GetUnits().GetFormatOptions(SpecTypeId.Length).GetUnitTypeId();
            return UnitUtils.ConvertFromInternalUnits(internalFeet, lengthUnit);
        }

        public static string Label(Document doc, double internalFeet)
        {
            return UnitFormatUtils.Format(doc.GetUnits(), SpecTypeId.Length, internalFeet, false);
        }

        public static bool TryRead(Document doc, string text, out double internalFeet)
        {
            return UnitFormatUtils.TryParse(doc.GetUnits(), SpecTypeId.Length, text, out internalFeet);
        }

        public static double FixedTolerance()
        {
            return UnitUtils.ConvertToInternalUnits(50, UnitTypeId.Millimeters);
        }

#if !PRE2022
        public static ForgeTypeId DataTypeOf(Parameter param)
        {
            return param.Definition.GetDataType();
        }
#endif
    }

    // ---- Card 4: warnings during batch writes -------------------------------
    public class WarningCollector : IFailuresPreprocessor
    {
        public List<string> Warnings { get; } = new List<string>();

        public FailureProcessingResult PreprocessFailures(FailuresAccessor accessor)
        {
            foreach (FailureMessageAccessor f in accessor.GetFailureMessages())
            {
                if (f.GetSeverity() == FailureSeverity.Warning)
                {
                    Warnings.Add(f.GetDescriptionText());
                    accessor.DeleteWarning(f);
                }
            }
            return FailureProcessingResult.Continue;
        }
    }

    public static class Failures
    {
        public static bool WriteCollectingWarnings(Document doc, WarningCollector collector)
        {
            using (var t = new Transaction(doc, "Renumber doors"))
            {
                t.Start();
                FailureHandlingOptions opts = t.GetFailureHandlingOptions();
                opts.SetFailuresPreprocessor(collector);
                t.SetFailureHandlingOptions(opts);
                return t.Commit() == TransactionStatus.Committed;
            }
        }
    }

    // ---- Card 5: workshared models ------------------------------------------
    public static class Worksharing
    {
        public static string ModelKey(Document doc)
        {
            if (doc.IsModelInCloud)
                return ModelPathUtils.ConvertModelPathToUserVisiblePath(doc.GetCloudModelPath());
            if (doc.IsWorkshared)
            {
                ModelPath central = doc.GetWorksharingCentralModelPath();
                if (central != null) return ModelPathUtils.ConvertModelPathToUserVisiblePath(central);
            }
            return string.IsNullOrEmpty(doc.PathName) ? doc.Title : doc.PathName;
        }

        public static List<ElementId> Editable(Document doc, IEnumerable<ElementId> targets,
                                               List<KeyValuePair<ElementId, string>> skipped)
        {
            var editable = new List<ElementId>();
            foreach (ElementId id in targets)
            {
                if (doc.IsWorkshared)
                {
                    string owner;
                    CheckoutStatus status = WorksharingUtils.GetCheckoutStatus(doc, id, out owner);
                    if (status == CheckoutStatus.OwnedByOtherUser)
                    {
                        skipped.Add(new KeyValuePair<ElementId, string>(id, "Owned by " + owner));
                        continue;
                    }

                    ModelUpdatesStatus updates = WorksharingUtils.GetModelUpdatesStatus(doc, id);
                    if (updates == ModelUpdatesStatus.UpdatedInCentral ||
                        updates == ModelUpdatesStatus.DeletedInCentral)
                    {
                        skipped.Add(new KeyValuePair<ElementId, string>(id, "Changed in central"));
                        continue;
                    }
                }
                editable.Add(id);
            }
            if (!doc.IsWorkshared || editable.Count == 0) return editable;

            // Borrow in one call before the transaction; write only what Revit returns.
            var owned = new HashSet<ElementId>(WorksharingUtils.CheckoutElements(doc, editable));
            var borrowed = new List<ElementId>();
            foreach (ElementId id in editable)
            {
                if (owned.Contains(id)) borrowed.Add(id);
                else skipped.Add(new KeyValuePair<ElementId, string>(id, "Could not be borrowed"));
            }
            return borrowed;
        }
    }

    // ---- Card 6: progress on Revit's own thread ------------------------------
    public static class Progress
    {
        [System.Runtime.InteropServices.DllImport("user32.dll")]
        public static extern bool EnableWindow(IntPtr hWnd, bool enable);

        // The run with Revit's window disabled, progress repainted, the result checked and the window
        // enabled again whatever happens.
        public static int Run(Document doc, IntPtr revitWindow, IList<ElementId> ids, Func<bool> cancelRequested)
        {
            bool cancelled = false, kept = false;
            try
            {
                EnableWindow(revitWindow, false);
                using (var t = new Transaction(doc, "Update door data"))
                {
                    t.Start();
                    for (int i = 0; i < ids.Count; i++)
                    {
                        if (i % 25 == 0)
                        {
                            Pump();
                            if (cancelRequested()) { cancelled = true; break; }
                        }
                    }
                    if (cancelled) t.RollBack();
                    else kept = t.Commit() == TransactionStatus.Committed;
                }
            }
            finally
            {
                EnableWindow(revitWindow, true);
            }
            return cancelled ? -1 : (kept ? ids.Count : 0);
        }

        public static void Pump()
        {
            System.Windows.Threading.Dispatcher.CurrentDispatcher.Invoke(
                System.Windows.Threading.DispatcherPriority.Background,
                new Action(delegate { }));
        }
    }

    // ---- Card 9: Esc during a pick is an answer, not an error ----------------
    public class WallPickFilter : Autodesk.Revit.UI.Selection.ISelectionFilter
    {
        public bool AllowElement(Element element) { return element is Wall; }
        public bool AllowReference(Reference reference, XYZ position) { return false; }
    }

    [Transaction(TransactionMode.Manual)]
    public class PickCommand : IExternalCommand
    {
        public Result Execute(ExternalCommandData commandData, ref string message, ElementSet elements)
        {
            UIDocument uidoc = commandData.Application.ActiveUIDocument;
            Document doc = uidoc.Document;

            Reference picked;
            try
            {
                picked = uidoc.Selection.PickObject(
                    Autodesk.Revit.UI.Selection.ObjectType.Element,
                    new WallPickFilter(),
                    "Pick a wall (Esc to cancel)");
            }
            catch (Autodesk.Revit.Exceptions.OperationCanceledException)
            {
                return Result.Cancelled;
            }

            Element wall = doc.GetElement(picked);
            return wall == null ? Result.Cancelled : Result.Succeeded;
        }
    }

    // ---- Card 10: ask Revit for less ------------------------------------------
    public static class Speed
    {
        public static int ResetDoorSills(Document doc)
        {
            FilteredElementCollector doors = new FilteredElementCollector(doc)
                .OfCategory(BuiltInCategory.OST_Doors)
                .WhereElementIsNotElementType();

            var levels = new Dictionary<ElementId, Level>();
            foreach (Element e in new FilteredElementCollector(doc).OfClass(typeof(Level)))
                levels[e.Id] = (Level)e;

            ICollection<ElementId> doorIds = doors.ToElementIds();
            int changed = 0;

            using (var t = new Transaction(doc, "Reset door sill heights"))
            {
                t.Start();
                foreach (ElementId id in doorIds)
                {
                    Element door = doc.GetElement(id);
                    if (!levels.ContainsKey(door.LevelId)) continue;
                    Parameter sill = door.get_Parameter(BuiltInParameter.INSTANCE_SILL_HEIGHT_PARAM);
                    if (sill != null && !sill.IsReadOnly && sill.Set(0.0)) changed++;
                }
                if (t.Commit() != TransactionStatus.Committed) changed = 0;
            }
            return changed;
        }

        public static int CountInView(Document doc, View view)
        {
            Element first = new FilteredElementCollector(doc, view.Id)
                .OfCategory(BuiltInCategory.OST_Doors)
                .WhereElementIsNotElementType()
                .FirstElement();
            return first == null ? 0 : new FilteredElementCollector(doc, view.Id)
                .OfCategory(BuiltInCategory.OST_Doors)
                .WhereElementIsNotElementType()
                .GetElementCount();
        }
    }

    // ---- Data exchange: export and import by UniqueId, only changed cells -----
    public static class DataExchange
    {
        public static string UnitHeader(string name, Parameter parameter)
        {
            try { return name + " [" + LabelUtils.GetLabelForUnit(parameter.GetUnitTypeId()) + "]"; }
            catch (Autodesk.Revit.Exceptions.InvalidOperationException) { return name; }
        }

        public static bool TryParseValue(Document doc, Parameter parameter, string text, out double value)
        {
#if PRE2022
            value = 0;
            return false;       // Definition.GetDataType() needs Revit 2022; see the version matrix
#else
            return UnitFormatUtils.TryParse(doc.GetUnits(), parameter.Definition.GetDataType(), text, out value);
#endif
        }

        public static void ExportDoors(Document doc, string path)
        {
            var rows = new List<IList<string>> { new[] { "UniqueId", "Mark", "Comments" } };
            foreach (Element door in new FilteredElementCollector(doc)
                         .OfCategory(BuiltInCategory.OST_Doors).WhereElementIsNotElementType())
            {
                rows.Add(new[]
                {
                    door.UniqueId,
                    door.get_Parameter(BuiltInParameter.ALL_MODEL_MARK)?.AsString() ?? "",
                    door.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)?.AsString() ?? "",
                });
            }
            Db.DbCsv.Write(path, rows);
        }

        public static int ImportMarks(Document doc, string path)
        {
            List<string[]> read = Db.DbCsv.Read(path);
            if (read.Count < 2) return 0;
            var skipped = new List<string>();
            Dictionary<string, int> columns = Db.DbCsv.ColumnMap(read[0]);
            if (!columns.ContainsKey("UniqueId") || !columns.ContainsKey("Mark")) return 0;

            var planned = new List<KeyValuePair<Parameter, string>>();
            for (int i = 1; i < read.Count; i++)
            {
                string uniqueId = (Db.DbCsv.Cell(read[i], columns["UniqueId"]) ?? "").Trim();
                Element element = uniqueId.Length == 0 ? null : doc.GetElement(uniqueId);
                if (element == null) { skipped.Add("Row " + (i + 1) + ": not in this model"); continue; }
                Parameter mark = element.get_Parameter(BuiltInParameter.ALL_MODEL_MARK);
                string newText = Db.DbCsv.Cell(read[i], columns["Mark"]);
                if (mark == null || newText == null || newText == (mark.AsString() ?? "")) continue;
                if (mark.IsReadOnly) { skipped.Add(element.Id + ": Mark is read-only"); continue; }
                planned.Add(new KeyValuePair<Parameter, string>(mark, newText));
            }
            if (planned.Count == 0) return 0;

            int changed = 0;
            using (var t = new Transaction(doc, "Update door marks from CSV"))
            {
                t.Start();
                foreach (KeyValuePair<Parameter, string> item in planned)
                    if (item.Key.Set(item.Value)) changed++;
                if (t.Commit() != TransactionStatus.Committed) changed = 0;
            }
            return changed;
        }
    }

    // ---- Card 11: model traps ------------------------------------------------
    public static class ModelTraps
    {
        public static string ModelReason(Element element, bool willMoveOrDelete)
        {
            if (element.GroupId != ElementId.InvalidElementId)
                return "In a group - edit the group type";
            if (willMoveOrDelete && element.Pinned)
                return "Pinned";
            DesignOption option = element.DesignOption;
            if (option != null && !option.IsPrimary)
                return "In design option '" + option.Name + "' (not primary)";
            if (element.HasPhases() && element.DemolishedPhaseId != ElementId.InvalidElementId)
                return "Demolished";
            FamilyInstance instance = element as FamilyInstance;
            if (instance != null && instance.SuperComponent != null)
                return "Nested in another family";
            return null;
        }

        public static int LinkCount(Document doc)
        {
            return new FilteredElementCollector(doc).OfClass(typeof(RevitLinkInstance)).GetElementCount();
        }

        /// <summary>The issued revisions shown on this sheet, as "number description". A job that changes
        /// sheets leaves a sheet with any of them out unless the user chose to include it.</summary>
        public static IList<string> IssuedRevisions(Document doc, ViewSheet sheet)
        {
            var issued = new List<string>();
            foreach (ElementId id in sheet.GetAllRevisionIds())
            {
                Revision revision = doc.GetElement(id) as Revision;
                if (revision != null && revision.Issued)
                    issued.Add(revision.RevisionNumber + " " + revision.Description);
            }
            return issued;
        }

        public static int UsersOfType(Document doc, Element sample)
        {
            ElementId typeId = sample.GetTypeId();
            int count = 0;
            foreach (Element other in new FilteredElementCollector(doc)
                         .OfCategoryId(sample.Category.Id).WhereElementIsNotElementType())
                if (other.GetTypeId() == typeId) count++;
            return count;
        }
    }

    // ---- Common jobs (references/recipes.md): the members that page names ----
    public static class Recipes
    {
        public static readonly BuiltInCategory[] Categories =
        {
            BuiltInCategory.OST_Doors, BuiltInCategory.OST_Windows, BuiltInCategory.OST_Walls,
            BuiltInCategory.OST_Floors, BuiltInCategory.OST_Rooms,
            BuiltInCategory.OST_StructuralFraming, BuiltInCategory.OST_StructuralColumns,
            BuiltInCategory.OST_StructuralFoundation, BuiltInCategory.OST_Rebar,
            BuiltInCategory.OST_DuctCurves, BuiltInCategory.OST_DuctFitting,
            BuiltInCategory.OST_MechanicalEquipment, BuiltInCategory.OST_DuctTerminal, BuiltInCategory.OST_MEPSpaces,
            BuiltInCategory.OST_PipeCurves, BuiltInCategory.OST_PipeFitting, BuiltInCategory.OST_PlumbingFixtures,
            BuiltInCategory.OST_CableTray, BuiltInCategory.OST_Conduit, BuiltInCategory.OST_ElectricalEquipment,
            BuiltInCategory.OST_ElectricalFixtures, BuiltInCategory.OST_LightingFixtures,
            BuiltInCategory.OST_Sheets, BuiltInCategory.OST_Views, BuiltInCategory.OST_Grids, BuiltInCategory.OST_Levels
        };

        public static bool CanPlace(Document doc, ViewSheet sheet, View view)
        {
            return Viewport.CanAddViewToSheet(doc, sheet.Id, view.Id);
        }

        public static ViewSheet NewSheet(Document doc, ElementId titleBlockTypeId, string number, string name)
        {
            ViewSheet sheet = ViewSheet.Create(doc, titleBlockTypeId);
            sheet.SheetNumber = number;
            sheet.Name = name;
            return sheet;
        }

        public static int WarningCount(Document doc)
        {
            IList<FailureMessage> warnings = doc.GetWarnings();
            return warnings.Count;
        }

        public static int DeleteAndCount(Document doc, ICollection<ElementId> ids)
        {
            ICollection<ElementId> removed = doc.Delete(ids);     // includes everything that depended on them
            return removed.Count;
        }

#if !PRE2022
        public static bool ExportPdf(Document doc, string folder, IList<ElementId> sheetIds)
        {
            var options = new PDFExportOptions();
            options.Combine = false;
            return doc.Export(folder, sheetIds, options);
        }
#endif
    }

    // ---- Card 12: families ---------------------------------------------------
    /// <summary>Reload answers for an existing family. Keeps project values unless the user chose to overwrite.</summary>
    public class KeepValuesLoadOptions : IFamilyLoadOptions
    {
        private readonly bool overwrite;
        public KeepValuesLoadOptions(bool overwrite) { this.overwrite = overwrite; }

        public bool OnFamilyFound(bool familyInUse, out bool overwriteParameterValues)
        {
            overwriteParameterValues = overwrite;
            return true;
        }

        public bool OnSharedFamilyFound(Family sharedFamily, bool familyInUse,
                                        out FamilySource source, out bool overwriteParameterValues)
        {
            source = FamilySource.Family;
            overwriteParameterValues = overwrite;
            return true;
        }
    }

    public static class Families
    {
        /// <summary>Load a family file, or find it when it is already in the project. Call inside a transaction.</summary>
        public static Family LoadOrFind(Document doc, string path, out bool wasLoaded)
        {
            Family family;
            wasLoaded = doc.LoadFamily(path, new KeepValuesLoadOptions(false), out family);
            if (family != null) return family;
            string name = System.IO.Path.GetFileNameWithoutExtension(path);
            foreach (Family existing in new FilteredElementCollector(doc).OfClass(typeof(Family)))
                if (existing.Name == name) return existing;
            return null;                                   // report: "<file> could not be loaded"
        }

        /// <summary>Place one instance on a level. Call inside a transaction.</summary>
        public static FamilyInstance PlaceOnLevel(Document doc, FamilySymbol symbol, XYZ point, Level level)
        {
            if (!symbol.IsActive)
            {
                symbol.Activate();
                doc.Regenerate();                          // the activated type's geometry exists after this
            }
            return doc.Create.NewFamilyInstance(point, symbol, level,
                Autodesk.Revit.DB.Structure.StructuralType.NonStructural);
        }

        /// <summary>Edit a loaded family and load it back. Call with no transaction open in the project.</summary>
        public static string EditAndReload(Document doc, Family family, Func<Document, bool> edit)
        {
            if (family.IsInPlace) return "In-place family - edit it in the model";
            if (!family.IsEditable) return "Revit does not allow this family to be edited";
            Document famDoc = doc.EditFamily(family);
            try
            {
                bool kept;
                using (var t = new Transaction(famDoc, "Edit family"))
                {
                    t.Start();
                    if (famDoc.FamilyManager.CurrentType == null) famDoc.FamilyManager.NewType("Default");
                    kept = edit(famDoc) && t.Commit() == TransactionStatus.Committed;
                    if (t.HasStarted() && !t.HasEnded()) t.RollBack();
                }
                if (!kept) return "Revit did not keep the change in the family";
                famDoc.LoadFamily(doc, new KeepValuesLoadOptions(false));
                return null;                               // null = done
            }
            finally
            {
                famDoc.Close(false);
            }
        }
    }

    // ---- Card 13: shared parameters -------------------------------------------
    public static class SharedParameters
    {
        /// <summary>Open a shared parameter file without leaving the user's setting changed.</summary>
        public static ExternalDefinition FindDefinition(Autodesk.Revit.ApplicationServices.Application app,
                                                        string sharedFile, Guid guid)
        {
            string before = app.SharedParametersFilename;
            try
            {
                app.SharedParametersFilename = sharedFile;
                DefinitionFile file = app.OpenSharedParameterFile();      // null if the file does not exist
                if (file == null) return null;
                foreach (DefinitionGroup group in file.Groups)
                    foreach (Definition definition in group.Definitions)
                    {
                        ExternalDefinition external = definition as ExternalDefinition;
                        if (external != null && external.GUID == guid) return external;
                    }
                return null;
            }
            finally
            {
                app.SharedParametersFilename = before;                    // put the user's file back
            }
        }

        /// <summary>Bind a shared parameter to more categories without dropping the ones it already has.
        /// Call inside a transaction. Returns false when Revit refused the binding.</summary>
        public static bool BindToCategories(Document doc, ExternalDefinition definition,
                                            IEnumerable<BuiltInCategory> wanted, bool instance)
        {
            var app = doc.Application;
            CategorySet categories = app.Create.NewCategorySet();
            // The project's own copy of the parameter, found by GUID; null when the project does not have it yet.
            SharedParameterElement inProject = SharedParameterElement.Lookup(doc, definition.GUID);
            Definition key = inProject != null ? (Definition)inProject.GetDefinition() : definition;
            Binding existing = inProject != null ? doc.ParameterBindings.get_Item(key) : null;
            ElementBinding existingElements = existing as ElementBinding;
            if (existingElements != null)
                foreach (Category category in existingElements.Categories) categories.Insert(category);
            foreach (BuiltInCategory bic in wanted)
            {
                Category category = Category.GetCategory(doc, bic);
                if (category != null && category.AllowsBoundParameters) categories.Insert(category);
            }
            Binding binding = instance ? (Binding)app.Create.NewInstanceBinding(categories)
                                       : app.Create.NewTypeBinding(categories);
#if PRE2022
            return existing == null
                ? doc.ParameterBindings.Insert(definition, binding, BuiltInParameterGroup.PG_DATA)
                : doc.ParameterBindings.ReInsert(key, binding, BuiltInParameterGroup.PG_DATA);
#else
            return existing == null
                ? doc.ParameterBindings.Insert(definition, binding, GroupTypeId.Data)
                : doc.ParameterBindings.ReInsert(key, binding, GroupTypeId.Data);
#endif
        }

        /// <summary>Read or write a shared parameter by GUID, never by name.</summary>
        public static Parameter SharedParameter(Element element, Guid guid)
        {
            return element.get_Parameter(guid);                          // null when the element does not have it
        }
    }

    // ---- Card 14: IFC export --------------------------------------------------
    public static class IfcExport
    {
        /// <summary>Export one 3D view to IFC and leave the model exactly as it was.
        /// Returns null when the file was written, or the reason it was not.</summary>
        public static string ExportViewToIfc(Document doc, View3D view, string folder, string fileName,
                                             IDictionary<string, string> namedOptions)
        {
            if (!OptionalFunctionalityUtils.IsIFCAvailable())
                return "IFC export is not available in this Revit installation";

            var options = new IFCExportOptions();
            options.FilterViewId = view.Id;                       // only what this view shows
            if (namedOptions != null)
                foreach (KeyValuePair<string, string> pair in namedOptions)
                    options.AddOption(pair.Key, pair.Value);      // the user's IFC setup, passed by name

            bool written;
            using (var t = new Transaction(doc, "Export IFC"))
            {
                t.Start();
                try
                {
                    written = doc.Export(folder, fileName, options);
                }
                finally
                {
                    if (t.HasStarted() && !t.HasEnded()) t.RollBack();   // export only: nothing is kept
                }
            }
            return written ? null : "Revit did not write the IFC file";
        }
    }

    // ---- Card 16: views and sheets ---------------------------------------------
    public static class ViewsAndSheets
    {
        /// <summary>Size of each view as it would sit on this sheet, label included, in feet of sheet space.
        /// Places the views for a moment and rolls the placement back: the model and the Undo list do not change.
        /// Call it with no transaction open. Views Revit refuses for this sheet are not in the result.</summary>
        public static IDictionary<ElementId, Outline> MeasureOnSheet(Document doc, ViewSheet sheet, IList<ElementId> viewIds)
        {
            var sizes = new Dictionary<ElementId, Outline>();
            if (sheet.IsPlaceholder) return sizes;                        // a placeholder sheet holds no views
            var placed = new Dictionary<ElementId, Element>();
            using (var t = new Transaction(doc, "Measure views"))
            {
                t.Start();
                try
                {
                    foreach (ElementId viewId in viewIds)
                    {
                        if (doc.GetElement(viewId) is ViewSchedule)
                            placed[viewId] = ScheduleSheetInstance.Create(doc, sheet.Id, viewId, XYZ.Zero);
                        else if (Viewport.CanAddViewToSheet(doc, sheet.Id, viewId))
                            placed[viewId] = Viewport.Create(doc, sheet.Id, viewId, XYZ.Zero);
                    }
                    doc.Regenerate();                                     // once per sheet, not once per view
                    foreach (KeyValuePair<ElementId, Element> pair in placed)
                    {
                        if (pair.Value == null) continue;                 // nothing was placed, e.g. an empty view
                        Outline size = PaperOutline(pair.Value, sheet);
                        if (size != null) sizes[pair.Key] = size;
                    }
                }
                finally
                {
                    if (t.HasStarted() && !t.HasEnded()) t.RollBack();   // measuring only: nothing is kept
                }
            }
            return sizes;
        }

        /// <summary>Where a viewport or a placed schedule sits on its sheet, label included, in feet of sheet space.</summary>
        public static Outline PaperOutline(Element placed, ViewSheet sheet)
        {
            Viewport viewport = placed as Viewport;
            if (viewport != null)
            {
                Outline box = viewport.GetBoxOutline();                   // the view and its annotation, no label
                var all = new Outline(box.MinimumPoint, box.MaximumPoint);
                Outline label = viewport.GetLabelOutline();
                if (label != null && !label.IsEmpty)
                {
                    all.AddPoint(label.MinimumPoint);
                    all.AddPoint(label.MaximumPoint);
                }
                return all;
            }
            BoundingBoxXYZ drawn = placed.get_BoundingBox(sheet);         // schedules, text, images, imports
            return drawn == null ? null : new Outline(drawn.Min, drawn.Max);
        }

        /// <summary>Everything already on the sheet that new views must not cover. The title block,
        /// its revision schedule and guide grids are not in the list.</summary>
        public static IList<Outline> Occupied(Document doc, ViewSheet sheet)
        {
            var taken = new List<Outline>();
            var titleBlocks = new ElementId(BuiltInCategory.OST_TitleBlocks);
            var guideGrids = new ElementId(BuiltInCategory.OST_GuideGrid);
            foreach (Element element in new FilteredElementCollector(doc, sheet.Id).WhereElementIsNotElementType())
            {
                if (element.Category == null) continue;
                if (element.Category.Id == titleBlocks || element.Category.Id == guideGrids) continue;
                ScheduleSheetInstance schedule = element as ScheduleSheetInstance;
                if (schedule != null && schedule.IsTitleblockRevisionSchedule) continue;
                Outline outline = PaperOutline(element, sheet);
                if (outline != null) taken.Add(outline);
            }
            return taken;
        }

        /// <summary>The title block's outline on the sheet, or null when the sheet has none or more than one.
        /// Zones and margins are measured from this, not from the sheet origin.</summary>
        public static Outline TitleBlockOutline(Document doc, ViewSheet sheet)
        {
            IList<Element> blocks = new FilteredElementCollector(doc, sheet.Id)
                .OfCategory(BuiltInCategory.OST_TitleBlocks).WhereElementIsNotElementType().ToElements();
            if (blocks.Count != 1) return null;                           // none or several: report the sheet, do not guess
            BoundingBoxXYZ box = blocks[0].get_BoundingBox(sheet);
            return box == null ? null : new Outline(box.Min, box.Max);
        }

        /// <summary>Why this view must not be placed as it is, or null when its size is under control.
        /// Only model views have a crop region: legends, drafting views and schedules are never reported.</summary>
        public static string CropReason(View view)
        {
            bool canCrop = view is ViewPlan || view is ViewSection || view is View3D;
            return canCrop && !view.CropBoxActive ? "Crop region off" : null;
        }

        /// <summary>Why the tool must not change this view's scale, or null when it may.</summary>
        public static string FixedScaleReason(Document doc, View view)
        {
            View3D view3D = view as View3D;
            if (view3D != null && view3D.IsPerspective)
                return "Perspective view: it has no scale";
            if (view.ViewTemplateId != ElementId.InvalidElementId)
                return "Uses view template '" + doc.GetElement(view.ViewTemplateId).Name + "': scale left as it is";
            ElementId primary = view.GetPrimaryViewId();
            if (primary != ElementId.InvalidElementId)
                return "Dependent view: scale follows '" + doc.GetElement(primary).Name + "'";
            return null;
        }
    }

    // ---- Card 15: docked panels -----------------------------------------------
    public class PanelApp : IExternalApplication
    {
        // Fixed for the life of the tool: Revit stores the user's layout under this id.
        public static readonly DockablePaneId PaneId = new DockablePaneId(new Guid("6f1c2a4e-3b7d-4c55-9a0e-2d8b7f41c9a3"));
        private static ExternalEvent panelEvent;
        private static CommentsPanel panel;

        public Result OnStartup(UIControlledApplication app)
        {
            var handler = new PanelHandler();
            panelEvent = ExternalEvent.Create(handler);
            panel = new CommentsPanel(handler, panelEvent);
            app.RegisterDockablePane(PaneId, "Set Comments", panel);
            app.ViewActivated += (sender, e) => panel.ShowModel(e.Document);
            app.ControlledApplication.DocumentClosing += (sender, e) => panel.ShowModel(null);
            return Result.Succeeded;
        }

        public Result OnShutdown(UIControlledApplication app)
        {
            panelEvent?.Dispose();
            return Result.Succeeded;
        }
    }

    /// <summary>Runs queued panel work inside Revit's turn, on the model active at that moment.</summary>
    public sealed class PanelHandler : IExternalEventHandler
    {
        public Func<UIApplication, string> Work;
        public Action<UIApplication, string> Done;

        public void Execute(UIApplication app)
        {
            if (Work == null) return;
            string result = "Could not finish. Check the selection and try again.";
            try { result = Work(app); }
            catch (Exception) { /* log; never show raw exception text */ }
            finally { Work = null; }
            Done?.Invoke(app, result);
        }

        public string GetName() => "Set Comments";
    }

    /// <summary>The panel itself: a WPF page that Revit docks. Built in code here; XAML works the same.</summary>
    public class CommentsPanel : System.Windows.Controls.Page, IDockablePaneProvider
    {
        private readonly PanelHandler handler;
        private readonly ExternalEvent panelEvent;
        private readonly System.Windows.Controls.TextBlock modelText = new System.Windows.Controls.TextBlock();
        private readonly System.Windows.Controls.TextBox valueBox = new System.Windows.Controls.TextBox();
        private readonly System.Windows.Controls.Button applyButton = new System.Windows.Controls.Button { Content = "Apply to selection" };
        private readonly System.Windows.Controls.TextBlock statusText = new System.Windows.Controls.TextBlock();

        public CommentsPanel(PanelHandler handler, ExternalEvent panelEvent)
        {
            this.handler = handler;
            this.panelEvent = panelEvent;
            var stack = new System.Windows.Controls.StackPanel { Margin = new System.Windows.Thickness(10) };
            stack.Children.Add(modelText);
            stack.Children.Add(valueBox);
            stack.Children.Add(applyButton);
            stack.Children.Add(statusText);
            Content = stack;
            applyButton.Click += Apply_Click;
            handler.Done = (app, result) =>               // Execute runs on Revit's thread, which owns the panel
            {
                ShowModel(app.ActiveUIDocument?.Document);
                statusText.Text = result;
            };
            ShowModel(null);
        }

        public void SetupDockablePane(DockablePaneProviderData data)
        {
            data.FrameworkElement = this;
            data.InitialState = new DockablePaneState
            {
                DockPosition = DockPosition.Tabbed,
                TabBehind = DockablePanes.BuiltInDockablePanes.ProjectBrowser
            };
            data.VisibleByDefault = false;                // the user opens it from the ribbon
        }

        /// <summary>Name the model the panel acts on, and disable Apply when there is none.</summary>
        public void ShowModel(Document doc)
        {
            bool usable = doc != null && !doc.IsFamilyDocument;
            modelText.Text = usable ? "Model: " + doc.Title : "Open a project to use this panel.";
            applyButton.IsEnabled = usable && handler.Work == null;
        }

        private void Apply_Click(object sender, System.Windows.RoutedEventArgs e)
        {
            if (handler.Work != null) return;
            string value = valueBox.Text;                 // read the panel now; no Revit calls in a click
            applyButton.IsEnabled = false;
            statusText.Text = "Waiting for Revit...";
            handler.Work = app => SetComments(app, value);
            try
            {
                if (panelEvent.Raise() == ExternalEventRequest.Accepted) return;
            }
            catch (Exception) { }
            handler.Work = null;
            applyButton.IsEnabled = true;
            statusText.Text = "Revit did not accept Apply. Try again when it is ready.";
        }

        private static string SetComments(UIApplication app, string value)
        {
            UIDocument uidoc = app.ActiveUIDocument;
            if (uidoc == null || uidoc.Document.IsFamilyDocument) return "Open a project first. Nothing was changed.";
            Document doc = uidoc.Document;
            var targets = new List<Parameter>();
            int skipped = 0;
            foreach (ElementId id in uidoc.Selection.GetElementIds())
            {
                Parameter p = doc.GetElement(id)?.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS);
                if (p == null || p.IsReadOnly || p.StorageType != StorageType.String) { skipped++; continue; }
                if (doc.IsWorkshared && (WorksharingUtils.GetCheckoutStatus(doc, id) == CheckoutStatus.OwnedByOtherUser ||
                    WorksharingUtils.GetModelUpdatesStatus(doc, id) == ModelUpdatesStatus.UpdatedInCentral ||
                    WorksharingUtils.GetModelUpdatesStatus(doc, id) == ModelUpdatesStatus.DeletedInCentral)) { skipped++; continue; }
                if ((p.AsString() ?? "") != value) targets.Add(p);
            }
            if (targets.Count == 0) return doc.Title + ": no selected element needs this change. Nothing was changed.";
            using (var t = new Transaction(doc, "Set Comments"))
            {
                if (t.Start() != TransactionStatus.Started) return "Revit did not start the edit. Nothing was changed.";
                int changed = 0;
                foreach (Parameter p in targets) if (p.Set(value)) changed++;
                if (t.Commit() != TransactionStatus.Committed) return "Revit did not keep the edit. Nothing was changed.";
                return doc.Title + ": changed " + changed + ", skipped " + (skipped + targets.Count - changed);
            }
        }
    }

    /// <summary>The ribbon button: shows the panel. Ribbon buttons are available only with a model open.</summary>
    [Transaction(TransactionMode.ReadOnly)]
    public class ShowPanelCommand : IExternalCommand
    {
        public Result Execute(ExternalCommandData data, ref string message, ElementSet elements)
        {
            data.Application.GetDockablePane(PanelApp.PaneId).Show();
            return Result.Succeeded;
        }
    }
}
