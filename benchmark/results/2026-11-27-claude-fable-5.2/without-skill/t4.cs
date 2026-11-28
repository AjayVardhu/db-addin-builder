// File: MoveUpCommand.cs
//
// Revit external command: asks for a distance in a small dialog, then moves the
// selected elements straight up (+Z) by that distance.
//
// ASSUMPTIONS (nobody was available to ask):
//  - "C# command" means an Autodesk Revit add-in command (IExternalCommand).
//  - Revit 2022 or newer (uses ForgeTypeId / SpecTypeId unit API). Compiles for
//    .NET Framework 4.8 (Revit 2022-2024) and .NET 8 (Revit 2025+); C# 7.3 syntax only.
//  - The typed distance is read in the PROJECT's length units (e.g. "500" = 500 mm in a
//    mm project). Anything Revit itself accepts also works: "1.2 m", "2' 6\"", "=300+200".
//  - "Up" means the model +Z direction. The value must be greater than zero;
//    negative values are rejected rather than silently moving elements down.
//  - If nothing is selected when the command starts, the user is asked to pick elements.
//  - Pinned elements, view-specific elements (annotations, detail items - they have no
//    elevation) and members of groups are skipped and reported, not moved.
//  - Project references needed: RevitAPI, RevitAPIUI, PresentationCore,
//    PresentationFramework, WindowsBase, System.Xaml (set <UseWPF>true</UseWPF>).
//    The dialog is built in code so no XAML file is required.

using System;
using System.Collections.Generic;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Interop;
using System.Windows.Media;
using Autodesk.Revit.Attributes;
using Autodesk.Revit.DB;
using Autodesk.Revit.UI;
using Autodesk.Revit.UI.Selection;

namespace AV.MoveUp
{
    [Transaction(TransactionMode.Manual)]
    [Regeneration(RegenerationOption.Manual)]
    public class MoveUpCommand : IExternalCommand
    {
        private const string Title = "Move Up";

        public Result Execute(ExternalCommandData commandData, ref string message, ElementSet elements)
        {
            UIApplication uiapp = commandData.Application;
            UIDocument uidoc = uiapp.ActiveUIDocument;
            if (uidoc == null)
            {
                message = "Open a model before running this command.";
                return Result.Failed;
            }

            Document doc = uidoc.Document;
            if (doc.IsReadOnly)
            {
                message = "This document is read-only, so elements cannot be moved.";
                return Result.Failed;
            }

            try
            {
                // 1. Selection: use what is already selected, otherwise ask the user to pick.
                ICollection<ElementId> selectedIds = uidoc.Selection.GetElementIds();
                if (selectedIds.Count == 0)
                {
                    try
                    {
                        IList<Reference> picked = uidoc.Selection.PickObjects(
                            ObjectType.Element,
                            "Select the elements to move up, then click Finish.");
                        selectedIds = picked.Select(r => r.ElementId).Distinct().ToList();
                    }
                    catch (Autodesk.Revit.Exceptions.OperationCanceledException)
                    {
                        return Result.Cancelled;
                    }

                    if (selectedIds.Count == 0)
                        return Result.Cancelled;
                }

                // 2. Split the selection into what can be moved and what cannot.
                var movable = new List<ElementId>();
                int pinned = 0, viewSpecific = 0, grouped = 0;

                foreach (ElementId id in selectedIds)
                {
                    Element e = doc.GetElement(id);
                    if (e == null) continue;

                    if (e.Pinned) { pinned++; continue; }
                    if (e.OwnerViewId != ElementId.InvalidElementId) { viewSpecific++; continue; }
                    if (e.GroupId != ElementId.InvalidElementId) { grouped++; continue; }

                    movable.Add(id);
                }

                string skippedText = BuildSkippedText(pinned, viewSpecific, grouped);

                if (movable.Count == 0)
                {
                    TaskDialog.Show(Title,
                        "None of the selected elements can be moved up." +
                        (skippedText.Length > 0 ? "\n\n" + skippedText : string.Empty));
                    return Result.Cancelled;
                }

                // 3. Ask for the distance. Parsing uses the project's own unit settings.
                Units units = doc.GetUnits();
                string unitLabel = GetLengthUnitLabel(units);

                var dialog = new DistanceWindow(movable.Count, unitLabel, text => ParseDistance(units, text));
                new WindowInteropHelper(dialog).Owner = uiapp.MainWindowHandle;

                if (dialog.ShowDialog() != true)
                    return Result.Cancelled;

                double distanceFeet = dialog.DistanceInternal; // Revit internal units (feet)

                // 4. Move everything in one call so related elements keep their relationships
                //    and the whole thing is a single Undo step.
                using (var tx = new Transaction(doc, "Move Elements Up"))
                {
                    tx.Start();
                    ElementTransformUtils.MoveElements(doc, movable, new XYZ(0, 0, distanceFeet));

                    if (tx.Commit() != TransactionStatus.Committed)
                    {
                        // The user cancelled a Revit warning/error dialog, so nothing changed.
                        return Result.Cancelled;
                    }
                }

                // 5. Only interrupt the user afterwards if something was left behind.
                if (skippedText.Length > 0)
                {
                    TaskDialog.Show(Title,
                        string.Format("Moved {0} element{1} up by {2}.\n\n{3}",
                            movable.Count,
                            movable.Count == 1 ? string.Empty : "s",
                            UnitFormatUtils.Format(units, SpecTypeId.Length, distanceFeet, false),
                            skippedText));
                }

                return Result.Succeeded;
            }
            catch (Autodesk.Revit.Exceptions.OperationCanceledException)
            {
                return Result.Cancelled;
            }
            catch (Exception ex)
            {
                // Any open transaction was rolled back by its using block.
                message = "The elements could not be moved: " + ex.Message;
                return Result.Failed;
            }
        }

        /// <summary>
        /// Turns the typed text into a distance in feet. Returns null when valid,
        /// otherwise a message to show the user.
        /// </summary>
        private static string ParseDistance(Units units, string text, out double feet)
        {
            feet = 0;

            if (string.IsNullOrWhiteSpace(text))
                return "Enter a distance.";

            string parseMessage;
            if (!UnitFormatUtils.TryParse(units, SpecTypeId.Length, text.Trim(), out feet, out parseMessage))
                return string.IsNullOrWhiteSpace(parseMessage) ? "That is not a valid distance." : parseMessage;

            if (double.IsNaN(feet) || double.IsInfinity(feet))
                return "That is not a valid distance.";

            if (feet <= 0)
                return "Enter a distance greater than zero.";

            // Revit cannot work with geometry further than about 10 miles out.
            if (feet > 30000)
                return "That distance is too large.";

            return null;
        }

        // Adapter so the window does not need to know about Revit types.
        private static DistanceParseResult ParseDistance(Units units, string text)
        {
            double feet;
            string error = ParseDistance(units, text, out feet);
            return new DistanceParseResult { Error = error, Value = feet };
        }

        private static string GetLengthUnitLabel(Units units)
        {
            try
            {
                ForgeTypeId unitId = units.GetFormatOptions(SpecTypeId.Length).GetUnitTypeId();
                return LabelUtils.GetLabelForUnit(unitId);
            }
            catch
            {
                return "project units";
            }
        }

        private static string BuildSkippedText(int pinned, int viewSpecific, int grouped)
        {
            var lines = new List<string>();
            if (pinned > 0) lines.Add(string.Format("  {0} pinned (unpin to move)", pinned));
            if (viewSpecific > 0) lines.Add(string.Format("  {0} annotation or detail element(s), which have no height", viewSpecific));
            if (grouped > 0) lines.Add(string.Format("  {0} inside a group (move the group, or edit it)", grouped));

            return lines.Count == 0
                ? string.Empty
                : "Not moved:\n" + string.Join("\n", lines);
        }
    }

    internal class DistanceParseResult
    {
        public string Error;   // null when the text is valid
        public double Value;   // feet
    }

    /// <summary>
    /// Small modal dialog with one text box. Built in code so the add-in needs no XAML.
    /// </summary>
    internal class DistanceWindow : Window
    {
        private readonly Func<string, DistanceParseResult> _parse;
        private readonly TextBox _input;
        private readonly TextBlock _error;

        /// <summary>Distance in Revit internal units (feet). Valid after OK.</summary>
        public double DistanceInternal { get; private set; }

        public DistanceWindow(int elementCount, string unitLabel, Func<string, DistanceParseResult> parse)
        {
            _parse = parse;

            Title = "Move Up";
            SizeToContent = SizeToContent.WidthAndHeight;
            ResizeMode = ResizeMode.NoResize;
            WindowStartupLocation = WindowStartupLocation.CenterOwner;
            ShowInTaskbar = false;
            MinWidth = 300;

            var root = new StackPanel { Margin = new Thickness(16) };

            root.Children.Add(new TextBlock
            {
                Text = string.Format("{0} element{1} will be moved up.",
                    elementCount, elementCount == 1 ? string.Empty : "s"),
                Margin = new Thickness(0, 0, 0, 12)
            });

            root.Children.Add(new TextBlock
            {
                Text = string.Format("Distance ({0})", unitLabel),
                Margin = new Thickness(0, 0, 0, 4)
            });

            _input = new TextBox { Padding = new Thickness(4, 3, 4, 3) };
            _input.TextChanged += (s, e) => ClearError();
            root.Children.Add(_input);

            _error = new TextBlock
            {
                Foreground = Brushes.Firebrick,
                TextWrapping = TextWrapping.Wrap,
                MaxWidth = 300,
                Margin = new Thickness(0, 4, 0, 0),
                Visibility = System.Windows.Visibility.Collapsed
            };
            root.Children.Add(_error);

            var buttons = new StackPanel
            {
                Orientation = Orientation.Horizontal,
                HorizontalAlignment = HorizontalAlignment.Right,
                Margin = new Thickness(0, 16, 0, 0)
            };

            var ok = new Button
            {
                Content = "Move Up",
                IsDefault = true, // Enter
                MinWidth = 80,
                Padding = new Thickness(8, 3, 8, 3),
                Margin = new Thickness(0, 0, 8, 0)
            };
            ok.Click += OnOk;

            var cancel = new Button
            {
                Content = "Cancel",
                IsCancel = true, // Esc
                MinWidth = 80,
                Padding = new Thickness(8, 3, 8, 3)
            };

            buttons.Children.Add(ok);
            buttons.Children.Add(cancel);
            root.Children.Add(buttons);

            Content = root;

            Loaded += (s, e) => _input.Focus();
        }

        private void OnOk(object sender, RoutedEventArgs e)
        {
            DistanceParseResult result = _parse(_input.Text);

            if (result.Error != null)
            {
                // Keep the dialog open so the user can correct the value.
                _error.Text = result.Error;
                _error.Visibility = System.Windows.Visibility.Visible;
                _input.Focus();
                _input.SelectAll();
                return;
            }

            DistanceInternal = result.Value;
            DialogResult = true;
        }

        private void ClearError()
        {
            if (_error == null) return;
            _error.Text = string.Empty;
            _error.Visibility = System.Windows.Visibility.Collapsed;
        }
    }
}
