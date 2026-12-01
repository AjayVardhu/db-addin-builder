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
}
