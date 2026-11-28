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
                    t.Commit();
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

        public static void PlaceThenTag(Document doc)
        {
            using (var tg = new TransactionGroup(doc, "Place and tag rooms"))
            {
                tg.Start();
                try
                {
                    using (var t1 = new Transaction(doc, "Place")) { t1.Start(); t1.Commit(); }
                    using (var t2 = new Transaction(doc, "Tag")) { t2.Start(); t2.Commit(); }
                    tg.Assimilate();
                }
                catch
                {
                    tg.RollBack();
                    throw;
                }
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
            return editable;
        }
    }

    // ---- Card 6: progress on Revit's own thread ------------------------------
    public static class Progress
    {
        public static void Pump()
        {
            System.Windows.Threading.Dispatcher.CurrentDispatcher.Invoke(
                System.Windows.Threading.DispatcherPriority.Background,
                new Action(delegate { }));
        }
    }
}
