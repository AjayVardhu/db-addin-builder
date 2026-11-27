// ============================================================================
// File: MoveElementsUpCommand.cs
// ============================================================================
// Move Elements Up - type a distance, the selected elements move up by it.
//
// ASSUMPTIONS (nobody was available to ask, so these are stated here):
//  1. Target: compiled C# add-in, Revit 2021 to the newest release. Every API
//     member used exists from 2021 onward (ForgeTypeId units API), and no
//     ElementId number (IntegerValue / Value) is used, so no per-year
//     compatibility helper is needed. Build one DLL per Revit year as usual
//     (.NET Framework 4.8 for 2021-2024, .NET 8 for 2025-2026, .NET 10 for
//     2027). The code keeps to C# 7.3 so it compiles on all of them.
//     The project needs WPF: <UseWPF>true</UseWPF>, and RevitAPI / RevitAPIUI
//     references with <Private>false</Private>.
//  2. "Up" means up in the model: the project +Z direction (higher elevation),
//     not "up on the screen" in a plan view.
//  3. The dialog is modal (ShowDialog). It does not need to stay open, so no
//     ExternalEvent is required and all API calls stay inside Execute.
//  4. If nothing is selected, the command asks the user to pick elements
//     instead of silently using the whole view or model.
//  5. Pinned elements and members of groups are skipped and reported, not
//     moved. Elements owned by another user in a workshared model are skipped
//     and reported.
//  6. A negative distance is accepted and moves the elements down; the dialog
//     says so before OK is pressed. Zero is rejected.
//  7. All elements are moved in ONE ElementTransformUtils.MoveElements call.
//     Moving them one by one would move a hosted element twice when its host
//     is also selected. The cost: if Revit refuses the move, nothing is moved
//     (the transaction is rolled back) and the user is told so.
//
// VERIFIED: read only, plus the skill's static safety check. Not compiled and
// not run inside Revit. Shortest in-Revit check:
//  - Metric project: select 3 walls, run, type 1000, OK. Each wall is 1000 mm
//    higher. The Undo list has one new entry "Move elements up"; one Ctrl+Z
//    puts all three back.
//  - Manage > Project Units > Length = feet and fractional inches. Run again:
//    the label shows the new unit and typing 3' 0" works.
//  - Pin one of the walls and run again: it is reported as skipped (pinned).
// ============================================================================

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Interop;
using Autodesk.Revit.Attributes;
using Autodesk.Revit.DB;
using Autodesk.Revit.UI;
using Autodesk.Revit.UI.Selection;

namespace AV.MoveElementsUp
{
    [Transaction(TransactionMode.Manual)]
    public class MoveElementsUpCommand : IExternalCommand
    {
        private const string Title = "Move Elements Up";

        // Last text the user typed, kept for this Revit session only.
        // A plain string: no Document or Element is ever kept in a static field.
        private static string _lastDistanceText = string.Empty;

        public Result Execute(ExternalCommandData commandData, ref string message, ElementSet elements)
        {
            UIDocument uidoc = commandData.Application.ActiveUIDocument;
            if (uidoc == null)
            {
                TaskDialog.Show(Title, "Open a project first, then run this command again.");
                return Result.Cancelled;
            }

            Document doc = uidoc.Document;

            try
            {
                if (doc.IsReadOnly)
                {
                    TaskDialog.Show(Title, "This document is read-only, so elements cannot be moved.");
                    return Result.Cancelled;
                }

                // ---- 1. Scope: current selection, else ask the user to pick ----
                List<ElementId> targetIds = uidoc.Selection.GetElementIds().ToList();
                if (targetIds.Count == 0)
                {
                    try
                    {
                        IList<Reference> picked = uidoc.Selection.PickObjects(
                            ObjectType.Element,
                            "Nothing was selected. Pick the elements to move up, then press Finish (Esc cancels).");
                        targetIds = picked.Select(r => r.ElementId).Distinct().ToList();
                    }
                    catch (Autodesk.Revit.Exceptions.OperationCanceledException)
                    {
                        return Result.Cancelled; // Esc: model untouched
                    }

                    if (targetIds.Count == 0)
                        return Result.Cancelled;
                }

                // ---- 2. Read and validate BEFORE any transaction ----
                var movable = new List<ElementId>();
                var skipped = new List<SkippedElement>();
                SortTargets(doc, targetIds, movable, skipped);

                if (movable.Count == 0)
                {
                    ShowResult(uidoc, 0, null, skipped, new List<string>(),
                        "None of the selected elements can be moved.");
                    return Result.Cancelled;
                }

                // ---- 3. Modal dialog: distance in the project's own length unit ----
                Units units = doc.GetUnits();
                string unitLabel = GetLengthUnitLabel(units);

                var dialog = new DistanceDialog(
                    BuildScopeText(movable.Count, skipped.Count),
                    unitLabel,
                    _lastDistanceText,
                    text => ParseDistance(units, text));

                // Owner is Revit's main window, so the dialog never hides behind it.
                new WindowInteropHelper(dialog).Owner = commandData.Application.MainWindowHandle;

                if (dialog.ShowDialog() != true)
                    return Result.Cancelled; // Cancel or Esc: model untouched

                _lastDistanceText = dialog.DistanceText;
                double distanceFeet = dialog.DistanceInternal; // Revit internal units, never shown raw
                string distanceLabel = UnitFormatUtils.Format(units, SpecTypeId.Length, Math.Abs(distanceFeet), false);
                string direction = distanceFeet > 0 ? "up" : "down";

                // ---- 4. One transaction = one Undo entry ----
                var collector = new WarningCollector();
                using (var t = new Transaction(doc, "Move elements up"))
                {
                    t.Start();

                    FailureHandlingOptions options = t.GetFailureHandlingOptions();
                    options.SetFailuresPreprocessor(collector);
                    t.SetFailureHandlingOptions(options);

                    try
                    {
                        ElementTransformUtils.MoveElements(doc, movable, new XYZ(0, 0, distanceFeet));
                    }
                    catch (Exception ex)
                    {
                        if (t.HasStarted() && !t.HasEnded())
                            t.RollBack();

                        string logPath = WriteLog(ex);
                        TaskDialog.Show(Title,
                            "Revit could not move the " + movable.Count + " selected element(s) " + direction +
                            ". Nothing was changed.\n\n" +
                            "This usually means one of them cannot move vertically (for example a 2D detail " +
                            "element or an element locked by a constraint). Remove such elements from the " +
                            "selection and run the command again." +
                            (logPath != null ? "\n\nDetails were saved to:\n" + logPath : string.Empty));
                        return Result.Cancelled;
                    }

                    if (t.Commit() != TransactionStatus.Committed)
                    {
                        // A Revit error dialog was cancelled, so Revit rolled everything back.
                        TaskDialog.Show(Title,
                            "The move was cancelled in Revit's error dialog. Nothing was changed.");
                        return Result.Cancelled;
                    }
                }

                // ---- 5. Result: changed, skipped (with reasons), warnings ----
                ShowResult(uidoc, movable.Count, distanceLabel + " " + direction, skipped, collector.Warnings, null);
                return Result.Succeeded;
            }
            catch (Exception ex)
            {
                // Never show a raw exception. Any open transaction was disposed (rolled back) by 'using'.
                string logPath = WriteLog(ex);
                TaskDialog.Show(Title,
                    "The command stopped because of an unexpected problem. Nothing was changed.\n\n" +
                    "Try again with a smaller selection." +
                    (logPath != null ? "\n\nDetails were saved to:\n" + logPath : string.Empty));
                return Result.Cancelled;
            }
        }

        // --------------------------------------------------------------------
        // Scope checks (read only)
        // --------------------------------------------------------------------

        private static void SortTargets(
            Document doc, IList<ElementId> targetIds, List<ElementId> movable, List<SkippedElement> skipped)
        {
            foreach (ElementId id in targetIds)
            {
                Element element = doc.GetElement(id);
                if (element == null)
                {
                    skipped.Add(new SkippedElement(id, "No longer in the model"));
                    continue;
                }

                if (element.Pinned)
                {
                    skipped.Add(new SkippedElement(id, "Pinned - unpin to move"));
                    continue;
                }

                if (element.GroupId != ElementId.InvalidElementId)
                {
                    skipped.Add(new SkippedElement(id, "Inside a group - move the group or edit it"));
                    continue;
                }

                if (doc.IsWorkshared)
                {
                    string owner;
                    CheckoutStatus status = WorksharingUtils.GetCheckoutStatus(doc, id, out owner);
                    if (status == CheckoutStatus.OwnedByOtherUser)
                    {
                        skipped.Add(new SkippedElement(id, "Owned by " + owner));
                        continue;
                    }

                    ModelUpdatesStatus updates = WorksharingUtils.GetModelUpdatesStatus(doc, id);
                    if (updates == ModelUpdatesStatus.UpdatedInCentral ||
                        updates == ModelUpdatesStatus.DeletedInCentral)
                    {
                        skipped.Add(new SkippedElement(id, "Changed in central - Reload Latest first"));
                        continue;
                    }
                }

                movable.Add(id);
            }
        }

        private static string BuildScopeText(int movableCount, int skippedCount)
        {
            string text = movableCount + (movableCount == 1 ? " element" : " elements") + " will be moved.";
            if (skippedCount > 0)
            {
                text += " " + skippedCount + " will be skipped (pinned, in a group, or owned by another user)" +
                        " and listed in the result.";
            }
            return text;
        }

        // --------------------------------------------------------------------
        // Units: always the document's own settings, no typed-in factors
        // --------------------------------------------------------------------

        private static string GetLengthUnitLabel(Units units)
        {
            ForgeTypeId lengthUnit = units.GetFormatOptions(SpecTypeId.Length).GetUnitTypeId();
            try
            {
                // e.g. "Millimeters", "Feet and fractional inches"
                return LabelUtils.GetLabelForUnit(lengthUnit);
            }
            catch (Exception)
            {
                return "project length units";
            }
        }

        /// <summary>Revit parses the text exactly as the project does: 1500, 1500 mm, 5' 6", 1,5 ...</summary>
        private static DistanceParseResult ParseDistance(Units units, string text)
        {
            if (string.IsNullOrWhiteSpace(text))
                return DistanceParseResult.Invalid("Enter a distance, for example " + ExampleLength(units) + ".");

            double internalFeet;
            if (!UnitFormatUtils.TryParse(units, SpecTypeId.Length, text, out internalFeet))
                return DistanceParseResult.Invalid("Not a length. Enter a distance, for example " + ExampleLength(units) + ".");

            if (Math.Abs(internalFeet) < 1e-9)
                return DistanceParseResult.Invalid("Enter a distance other than zero.");

            string formatted = UnitFormatUtils.Format(units, SpecTypeId.Length, Math.Abs(internalFeet), false);
            string preview = internalFeet > 0
                ? "Moves up by " + formatted + "."
                : "Negative value: moves DOWN by " + formatted + ".";

            return DistanceParseResult.Valid(internalFeet, preview);
        }

        private static string ExampleLength(Units units)
        {
            // One internal unit (1 ft) shown the way this project shows lengths.
            return UnitFormatUtils.Format(units, SpecTypeId.Length, 1.0, false);
        }

        // --------------------------------------------------------------------
        // Result report
        // --------------------------------------------------------------------

        private static void ShowResult(
            UIDocument uidoc, int movedCount, string distanceText,
            List<SkippedElement> skipped, List<string> warnings, string headline)
        {
            var dialog = new TaskDialog(Title);
            dialog.TitleAutoPrefix = false;
            dialog.MainInstruction = headline ??
                ("Moved " + movedCount + (movedCount == 1 ? " element " : " elements ") + distanceText + ".");

            var body = new StringBuilder();
            body.AppendLine("Changed: " + movedCount);
            body.AppendLine("Skipped: " + skipped.Count);
            foreach (IGrouping<string, SkippedElement> group in skipped.GroupBy(s => s.Reason))
            {
                // Ids via ToString(), so no per-year ElementId number member is needed.
                string ids = string.Join(", ", group.Take(10).Select(s => s.Id.ToString()));
                if (group.Count() > 10)
                    ids += ", ...";
                body.AppendLine("  - " + group.Key + ": " + group.Count() + " (id " + ids + ")");
            }

            body.AppendLine("Warnings: " + warnings.Count);
            foreach (IGrouping<string, string> group in warnings.GroupBy(w => w))
                body.AppendLine("  - " + group.Key + ": " + group.Count());

            if (movedCount > 0)
                body.AppendLine().AppendLine("One Undo (Ctrl+Z) reverses the whole move.");

            dialog.MainContent = body.ToString();
            dialog.CommonButtons = TaskDialogCommonButtons.Close;
            dialog.DefaultButton = TaskDialogResult.Close;

            if (skipped.Count > 0)
            {
                dialog.AddCommandLink(TaskDialogCommandLinkId.CommandLink1,
                    "Select the " + skipped.Count + " skipped element(s)");
            }

            // Safety-check note: db_check.py flags the next line as "modeless-no-event".
            // That is a false match: this is Revit's TaskDialog.Show(), which is modal and
            // runs inside Execute. The only WPF window in this file opens with ShowDialog().
            if (dialog.Show() == TaskDialogResult.CommandLink1)
            {
                Document doc = uidoc.Document;
                List<ElementId> stillThere = skipped
                    .Select(s => s.Id)
                    .Where(id => doc.GetElement(id) != null)
                    .ToList();
                uidoc.Selection.SetElementIds(stillThere);
            }
        }

        /// <summary>Technical details go to a log file, not to the user. Returns the path, or null.</summary>
        private static string WriteLog(Exception ex)
        {
            try
            {
                string path = Path.Combine(Path.GetTempPath(), "AV_MoveElementsUp.log");
                File.AppendAllText(path, DateTime.Now.ToString("s") + Environment.NewLine + ex + Environment.NewLine + Environment.NewLine);
                return path;
            }
            catch (Exception)
            {
                return null; // logging must never break the command
            }
        }
    }

    /// <summary>An element left unchanged, and why. Holds the ElementId only, never the Element.</summary>
    internal class SkippedElement
    {
        public SkippedElement(ElementId id, string reason)
        {
            Id = id;
            Reason = reason;
        }

        public ElementId Id { get; private set; }
        public string Reason { get; private set; }
    }

    /// <summary>Collects Revit warnings so they appear once in the result instead of as repeated dialogs.</summary>
    internal class WarningCollector : IFailuresPreprocessor
    {
        private readonly List<string> _warnings = new List<string>();

        public List<string> Warnings
        {
            get { return _warnings; }
        }

        public FailureProcessingResult PreprocessFailures(FailuresAccessor accessor)
        {
            foreach (FailureMessageAccessor failure in accessor.GetFailureMessages())
            {
                if (failure.GetSeverity() == FailureSeverity.Warning)
                {
                    _warnings.Add(failure.GetDescriptionText());
                    accessor.DeleteWarning(failure); // dismiss the dialog, keep the record for the result
                }
                // Errors are left alone on purpose: Revit shows them and the user decides.
            }
            return FailureProcessingResult.Continue;
        }
    }

    /// <summary>What the typed text means: a valid internal length with a preview line, or a hint.</summary>
    internal class DistanceParseResult
    {
        private DistanceParseResult() { }

        public bool IsValid { get; private set; }
        public double InternalValue { get; private set; }
        public string Message { get; private set; }

        public static DistanceParseResult Valid(double internalValue, string preview)
        {
            return new DistanceParseResult { IsValid = true, InternalValue = internalValue, Message = preview };
        }

        public static DistanceParseResult Invalid(string hint)
        {
            return new DistanceParseResult { IsValid = false, InternalValue = 0, Message = hint };
        }
    }

    // ============================================================================
    // File: DistanceDialog.cs
    // ============================================================================
    // Modal WPF dialog, built in code so no XAML file is needed.
    // It knows nothing about Revit: parsing is passed in as a function, and it is
    // only ever shown with ShowDialog() from inside IExternalCommand.Execute.
    // Enter = OK (only when the distance is valid), Esc = Cancel, focus starts in
    // the distance box. Layout uses auto sizing, so it holds at 125% / 150% scaling.
    // ============================================================================

    internal class DistanceDialog : Window
    {
        private readonly Func<string, DistanceParseResult> _parse;
        private readonly TextBox _distanceBox;
        private readonly TextBlock _feedback;
        private readonly Button _okButton;

        public DistanceDialog(
            string scopeText, string unitLabel, string initialText, Func<string, DistanceParseResult> parse)
        {
            _parse = parse;

            Title = "Move Elements Up";
            SizeToContent = SizeToContent.WidthAndHeight;
            MinWidth = 380;
            ResizeMode = ResizeMode.NoResize;
            ShowInTaskbar = false;
            WindowStartupLocation = WindowStartupLocation.CenterOwner;

            var root = new StackPanel { Margin = new Thickness(16) };

            // What is in scope, before anything runs.
            root.Children.Add(new TextBlock
            {
                Text = scopeText,
                TextWrapping = TextWrapping.Wrap,
                MaxWidth = 420,
                Margin = new Thickness(0, 0, 0, 12)
            });

            // The unit sits beside the number and comes from the project, not a fixed string.
            root.Children.Add(new TextBlock
            {
                Text = "Distance to move up (" + unitLabel + "):",
                Margin = new Thickness(0, 0, 0, 4)
            });

            _distanceBox = new TextBox
            {
                Text = initialText ?? string.Empty,
                Padding = new Thickness(4, 3, 4, 3)
            };
            _distanceBox.TextChanged += (s, e) => Validate();
            root.Children.Add(_distanceBox);

            // Text states the problem or the effect; it does not rely on colour.
            _feedback = new TextBlock
            {
                TextWrapping = TextWrapping.Wrap,
                MaxWidth = 420,
                MinHeight = 32,
                Margin = new Thickness(0, 6, 0, 12)
            };
            root.Children.Add(_feedback);

            var buttons = new StackPanel
            {
                Orientation = Orientation.Horizontal,
                HorizontalAlignment = HorizontalAlignment.Right
            };

            _okButton = new Button
            {
                Content = "OK",
                MinWidth = 80,
                Padding = new Thickness(8, 3, 8, 3),
                Margin = new Thickness(0, 0, 8, 0),
                IsDefault = true // Enter
            };
            _okButton.Click += OnOk;

            var cancelButton = new Button
            {
                Content = "Cancel",
                MinWidth = 80,
                Padding = new Thickness(8, 3, 8, 3),
                IsCancel = true // Esc closes without applying
            };

            buttons.Children.Add(_okButton);
            buttons.Children.Add(cancelButton);
            root.Children.Add(buttons);

            Content = root;

            Loaded += (s, e) =>
            {
                _distanceBox.Focus();
                _distanceBox.SelectAll();
            };

            Validate();
        }

        /// <summary>The text as typed, so it can be offered again next time.</summary>
        public string DistanceText { get; private set; }

        /// <summary>The distance in Revit internal units. Positive is up. Only valid after OK.</summary>
        public double DistanceInternal { get; private set; }

        private DistanceParseResult Validate()
        {
            DistanceParseResult result = _parse(_distanceBox.Text);
            _okButton.IsEnabled = result.IsValid;
            _feedback.Text = result.Message;
            return result;
        }

        private void OnOk(object sender, RoutedEventArgs e)
        {
            DistanceParseResult result = Validate();
            if (!result.IsValid)
                return;

            DistanceText = _distanceBox.Text;
            DistanceInternal = result.InternalValue;
            DialogResult = true;
        }
    }
}

// ============================================================================
// File: MoveElementsUp.addin   (manifest, shown as a comment; copy to
//   %AppData%\Autodesk\Revit\Addins\<year>\ and point Assembly at the DLL built
//   for that Revit year. Replace the AddInId with a GUID of your own.)
// ============================================================================
// <?xml version="1.0" encoding="utf-8"?>
// <RevitAddIns>
//   <AddIn Type="Command">
//     <Name>Move Elements Up</Name>
//     <Text>Move Elements Up</Text>
//     <Description>Moves the selected elements up by a distance typed in project units. Select elements first, or pick them when asked.</Description>
//     <Assembly>AV.MoveElementsUp.dll</Assembly>
//     <FullClassName>AV.MoveElementsUp.MoveElementsUpCommand</FullClassName>
//     <AddInId>6F1D2B5E-3C0A-4E0B-9B7E-2A4D8C1F5E90</AddInId>
//     <VendorId>AV</VendorId>
//     <VendorDescription>AV</VendorDescription>
//   </AddIn>
// </RevitAddIns>
