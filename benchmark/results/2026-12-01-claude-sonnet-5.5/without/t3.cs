// Revit add-in: modeless "Selection Monitor" window.
// Assumptions: Revit 2022-2024 (.NET Framework 4.8, WPF), single file, built as a class library
// referencing RevitAPI.dll, RevitAPIUI.dll, PresentationFramework, PresentationCore, WindowsBase, System.Xaml.
// Register with a .addin manifest pointing at SelectionMonitor.ShowMonitorCommand.
// Revit API calls are only legal inside an API context, so both the 2-second poll and the
// hide action run through ExternalEvents; a WPF DispatcherTimer only raises the poll event.

using System;
using System.Collections.Generic;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Threading;
using Autodesk.Revit.Attributes;
using Autodesk.Revit.DB;
using Autodesk.Revit.UI;

namespace SelectionMonitor
{
    [Transaction(TransactionMode.Manual)]
    public class ShowMonitorCommand : IExternalCommand
    {
        private static MonitorWindow _window;

        public Result Execute(ExternalCommandData data, ref string message, ElementSet elements)
        {
            try
            {
                // Reuse the existing window if it is already open.
                if (_window != null)
                {
                    _window.Activate();
                    return Result.Succeeded;
                }

                _window = new MonitorWindow();
                _window.Closed += (s, e) => _window = null;
                // Show (not ShowDialog) keeps it modeless so the user can keep working.
                _window.Show();
                return Result.Succeeded;
            }
            catch (Exception ex)
            {
                message = ex.Message;
                return Result.Failed;
            }
        }
    }

    /// <summary>Reads the selection count inside a valid Revit API context.</summary>
    public class CountHandler : IExternalEventHandler
    {
        public Action<int> OnCount;

        public void Execute(UIApplication app)
        {
            int count = 0;
            try
            {
                UIDocument uidoc = app.ActiveUIDocument;
                if (uidoc != null) count = uidoc.Selection.GetElementIds().Count;
            }
            catch { /* no active document, leave 0 */ }
            OnCount?.Invoke(count);
        }

        public string GetName() { return "SelectionMonitor.Count"; }
    }

    /// <summary>Hides the current selection in the active view.</summary>
    public class HideHandler : IExternalEventHandler
    {
        public Action<string> OnStatus;

        public void Execute(UIApplication app)
        {
            try
            {
                UIDocument uidoc = app.ActiveUIDocument;
                if (uidoc == null) { OnStatus?.Invoke("No active document."); return; }

                Document doc = uidoc.Document;
                View view = doc.ActiveView;
                ICollection<ElementId> ids = uidoc.Selection.GetElementIds();
                if (ids.Count == 0) { OnStatus?.Invoke("Nothing selected."); return; }

                // Only keep elements that can actually be hidden in this view
                // (e.g. skips elements already hidden or not hideable).
                List<ElementId> hideable = ids
                    .Where(id => doc.GetElement(id)?.CanBeHidden(view) == true)
                    .ToList();
                if (hideable.Count == 0) { OnStatus?.Invoke("Selected elements can't be hidden in this view."); return; }

                using (Transaction t = new Transaction(doc, "Hide selected elements"))
                {
                    t.Start();
                    view.HideElements(hideable);
                    t.Commit();
                }
                OnStatus?.Invoke("Hid " + hideable.Count + " element(s).");
            }
            catch (Exception ex)
            {
                OnStatus?.Invoke("Error: " + ex.Message);
            }
        }

        public string GetName() { return "SelectionMonitor.Hide"; }
    }

    public class MonitorWindow : Window
    {
        private readonly TextBlock _countText;
        private readonly TextBlock _statusText;
        private readonly ExternalEvent _countEvent;
        private readonly ExternalEvent _hideEvent;
        private readonly DispatcherTimer _timer;

        public MonitorWindow()
        {
            Title = "Selection Monitor";
            Width = 240;
            Height = 150;
            ResizeMode = ResizeMode.NoResize;
            Topmost = true; // stay visible above Revit while working

            var countHandler = new CountHandler();
            countHandler.OnCount = n => Dispatcher.BeginInvoke(new Action(() =>
                _countText.Text = "Selected: " + n));
            _countEvent = ExternalEvent.Create(countHandler);

            var hideHandler = new HideHandler();
            hideHandler.OnStatus = s => Dispatcher.BeginInvoke(new Action(() =>
                _statusText.Text = s));
            _hideEvent = ExternalEvent.Create(hideHandler);

            var panel = new StackPanel { Margin = new Thickness(10) };
            _countText = new TextBlock { Text = "Selected: 0", FontSize = 16, Margin = new Thickness(0, 0, 0, 8) };
            var button = new Button { Content = "Hide selected in view", Padding = new Thickness(6, 3, 6, 3) };
            button.Click += (s, e) => _hideEvent.Raise();
            _statusText = new TextBlock { Margin = new Thickness(0, 8, 0, 0), TextWrapping = TextWrapping.Wrap };

            panel.Children.Add(_countText);
            panel.Children.Add(button);
            panel.Children.Add(_statusText);
            Content = panel;

            // Timer ticks on the UI thread and only raises the event; Revit runs the handler
            // when it is idle. Raise() on an already-pending event is harmless.
            _timer = new DispatcherTimer { Interval = TimeSpan.FromSeconds(2) };
            _timer.Tick += (s, e) => _countEvent.Raise();
            _timer.Start();
            _countEvent.Raise(); // initial update

            Closed += (s, e) =>
            {
                _timer.Stop();
                _countEvent.Dispose();
                _hideEvent.Dispose();
            };
        }
    }
}
