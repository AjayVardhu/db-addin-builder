// SelectionMonitor - Revit add-in with a modeless window that shows the selected-element count
// (refreshed about every 2 seconds) and a button that hides the selection in the active view.
//
// ASSUMPTIONS (nobody was available to answer):
//  - Revit 2021 to 2027 API. The code uses only members present in all those years
//    (no ElementId.IntegerValue / .Value). Build for net48 (2021-2024) or net8.0-windows (2025+).
//  - Project is not required to be workshared; if it is, a view owned by another user is skipped with a message.
//  - "Hide" means View.HideElements (permanent hide in this view, one Undo entry), not temporary hide/isolate.
//  - Elements that cannot be hidden in the view (for example elements already hidden, or categories that cannot be hidden) are skipped and counted.
//  - Only one window is allowed; running the command again brings it forward.
//
// Manifest (SelectionMonitor.addin, place in %AppData%\Autodesk\Revit\Addins\<year>\):
//   <?xml version="1.0" encoding="utf-8"?>
//   <RevitAddIns><AddIn Type="Command">
//     <Name>Selection Monitor</Name>
//     <Assembly>C:\Path\To\SelectionMonitor.dll</Assembly>
//     <AddInId>6F2B7C1E-3D4A-4B8E-9C55-2A1D7E0B9F31</AddInId>
//     <FullClassName>SelectionMonitor.ShowMonitorCommand</FullClassName>
//     <VendorId>EXAMPLE</VendorId><VendorDescription>Example</VendorDescription>
//   </AddIn></RevitAddIns>
//
// Verify in Revit (not yet run in Revit): open a model, run the command, select 3 elements -> within about 2 s the
// window shows 3. Click "Hide selected in active view" -> they disappear from the view, window says 3 hidden,
// Ctrl+Z restores them in one step. Switch to another open model and click the button -> nothing changes.

using System;
using System.Collections.Generic;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Interop;
using System.Windows.Threading;
using Autodesk.Revit.Attributes;
using Autodesk.Revit.DB;
using Autodesk.Revit.UI;

namespace SelectionMonitor
{
    /// <summary>One handler, one request at a time. Every Revit API call happens in Execute (valid API context).</summary>
    public sealed class MonitorHandler : IExternalEventHandler
    {
        public enum RequestKind { None, Poll, Hide }

        public RequestKind Request = RequestKind.None;
        public Document SourceDoc;                 // the model the window was opened for
        public Action<int, string> Done;           // (selectedCount or -1 when unchanged, message or null)

        public void Execute(UIApplication app)
        {
            var kind = Request;
            Request = RequestKind.None;            // clear first: a new request may be queued after this one
            if (kind == RequestKind.None) return;

            int count = -1;
            string message = null;
            try
            {
                UIDocument uidoc = app.ActiveUIDocument;
                Document doc = uidoc == null ? null : uidoc.Document;

                if (doc == null)
                {
                    message = "No model is open.";
                    count = 0;
                }
                else if (SourceDoc == null || !SourceDoc.IsValidObject || !SourceDoc.Equals(doc))
                {
                    // The user switched models. Reading is harmless, writing is not allowed.
                    count = uidoc.Selection.GetElementIds().Count;
                    if (kind == RequestKind.Hide)
                        message = "Return to the model this window was opened in. Nothing changed.";
                }
                else if (kind == RequestKind.Poll)
                {
                    count = uidoc.Selection.GetElementIds().Count;
                }
                else
                {
                    count = uidoc.Selection.GetElementIds().Count;
                    message = HideSelection(uidoc, doc);
                }
            }
            catch (Exception)
            {
                // Never show a raw exception to the user.
                if (kind == RequestKind.Hide) message = "Revit could not hide the elements. Nothing changed.";
            }

            var done = Done;
            if (done != null) done(count, message);
        }

        private static string HideSelection(UIDocument uidoc, Document doc)
        {
            ICollection<ElementId> selected = uidoc.Selection.GetElementIds();
            if (selected.Count == 0)
                return "Nothing is selected. Select elements, then click Hide.";

            View view = doc.ActiveView;
            if (view == null || view is ViewSheet || view is ViewSchedule || view.ViewType == ViewType.Internal
                || view.ViewType == ViewType.ProjectBrowser || view.ViewType == ViewType.SystemBrowser)
                return "The active view cannot hide elements. Open a plan, section, elevation or 3D view.";

            if (view.IsTemporaryViewPropertiesModeEnabled())
                return "Turn off Temporary View Properties first. Nothing changed.";
            if (view.IsInTemporaryViewMode(TemporaryViewMode.TemporaryHideIsolate))
                return "Reset Temporary Hide/Isolate first. Nothing changed.";

            // Worksharing: the view is edited by this command, so skip if someone else owns it.
            if (doc.IsWorkshared)
            {
                CheckoutStatus status = WorksharingUtils.GetCheckoutStatus(doc, view.Id);
                if (status == CheckoutStatus.OwnedByOtherUser)
                    return "Another user is editing this view. Nothing changed.";
            }

            // Only hide what the view allows; count the rest as skipped.
            var toHide = new List<ElementId>();
            int skipped = 0;
            foreach (ElementId id in selected)
            {
                Element e = doc.GetElement(id);
                if (e == null || e is View || !e.CanBeHidden(view)) { skipped++; continue; }
                toHide.Add(id);
            }
            if (toHide.Count == 0)
                return "None of the " + selected.Count + " selected elements can be hidden in this view.";

            int hidden = 0;
            using (var t = new Transaction(doc, "Hide selected elements in view"))
            {
                if (t.Start() != TransactionStatus.Started)
                    return "Revit did not start the edit. Nothing changed.";
                try
                {
                    view.HideElements(toHide);
                }
                catch (Exception)
                {
                    t.RollBack();
                    return "Revit refused to hide these elements in this view. Nothing changed.";
                }
                TransactionStatus result = t.Commit();
                if (result != TransactionStatus.Committed)
                    return "Revit did not keep the change. Nothing changed.";
                hidden = toHide.Count;   // counted only after Committed
            }

            string msg = hidden + " hidden in view \"" + view.Name + "\".";
            if (skipped > 0) msg += " " + skipped + " skipped (cannot be hidden in this view).";
            return msg;
        }

        public string GetName() { return "Selection Monitor"; }
    }

    /// <summary>The window is built in code so this is a single file. It never calls the Revit API itself.</summary>
    public sealed class MonitorWindow : Window
    {
        private readonly ExternalEvent _event;
        private readonly MonitorHandler _handler;
        private readonly DispatcherTimer _timer;
        private readonly TextBlock _countText;
        private readonly TextBlock _statusText;
        private readonly Button _hideButton;
        private bool _closed;
        private bool _pollInFlight;
        private bool _hideInFlight;

        public MonitorWindow(UIApplication app, Document doc)
        {
            _handler = new MonitorHandler { SourceDoc = doc };
            _handler.Done = OnDone;
            _event = ExternalEvent.Create(_handler);

            Title = "Selection Monitor";
            Width = 280;
            SizeToContent = SizeToContent.Height;
            ResizeMode = ResizeMode.NoResize;
            WindowStartupLocation = WindowStartupLocation.Manual;
            Left = 80; Top = 160;

            var panel = new StackPanel { Margin = new Thickness(12) };
            panel.Children.Add(new TextBlock { Text = "Selected elements", FontSize = 12 });
            _countText = new TextBlock { Text = "...", FontSize = 28, FontWeight = FontWeights.SemiBold, Margin = new Thickness(0, 2, 0, 10) };
            panel.Children.Add(_countText);
            _hideButton = new Button { Content = "Hide selected in active view", Padding = new Thickness(8, 4, 8, 4) };
            _hideButton.Click += HideButton_Click;
            panel.Children.Add(_hideButton);
            _statusText = new TextBlock { Text = "", TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 8, 0, 0) };
            panel.Children.Add(_statusText);
            Content = panel;

            // Owner = Revit main window so this window stays above Revit and closes with it.
            new WindowInteropHelper(this) { Owner = app.MainWindowHandle };

            // The timer only asks Revit for a turn; the selection is read inside the handler.
            _timer = new DispatcherTimer { Interval = TimeSpan.FromSeconds(2) };
            _timer.Tick += (s, e) => RequestPoll();
            Loaded += (s, e) => { RequestPoll(); _timer.Start(); };
            Closed += (s, e) => OnWindowClosed();
        }

        private void RequestPoll()
        {
            if (_closed || _pollInFlight || _hideInFlight) return;   // skip a tick rather than queue a pile-up
            if (_handler.Request != MonitorHandler.RequestKind.None) return;
            _handler.Request = MonitorHandler.RequestKind.Poll;
            try
            {
                if (_event.Raise() == ExternalEventRequest.Accepted) { _pollInFlight = true; return; }
            }
            catch (Exception) { /* Revit not ready; the next tick retries. */ }
            _handler.Request = MonitorHandler.RequestKind.None;
        }

        private void HideButton_Click(object sender, RoutedEventArgs e)
        {
            if (_closed || _hideInFlight) return;
            _hideButton.IsEnabled = false;
            _hideInFlight = true;
            _handler.Request = MonitorHandler.RequestKind.Hide;   // replaces a queued poll; the hide wins
            try
            {
                if (_event.Raise() == ExternalEventRequest.Accepted) { _statusText.Text = "Working..."; return; }
            }
            catch (Exception) { /* fall through to retry state */ }
            _handler.Request = MonitorHandler.RequestKind.None;
            _hideInFlight = false;
            _hideButton.IsEnabled = true;
            _statusText.Text = "Revit is busy. Try again in a moment.";
        }

        private void OnDone(int count, string message)
        {
            // Called from the handler (Revit's UI thread); marshal anyway in case the dispatcher differs.
            Dispatcher.BeginInvoke(new Action(() =>
            {
                if (_closed) return;
                _pollInFlight = false;
                if (_hideInFlight && message != null) { _hideInFlight = false; _hideButton.IsEnabled = true; }
                if (count >= 0) _countText.Text = count.ToString();
                if (message != null) _statusText.Text = message;
                // A poll that was replaced by Hide will not report; clear the Hide state on its report only.
                if (!_hideInFlight) _hideButton.IsEnabled = true;
            }));
        }

        private void OnWindowClosed()
        {
            _closed = true;
            _timer.Stop();
            _handler.Request = MonitorHandler.RequestKind.None;   // cancel queued work
            _handler.Done = null;
            try { _event.Dispose(); } catch (Exception) { }
            ShowMonitorCommand.Current = null;
        }
    }

    [Transaction(TransactionMode.Manual)]
    public class ShowMonitorCommand : IExternalCommand
    {
        internal static MonitorWindow Current;

        public Result Execute(ExternalCommandData commandData, ref string message, ElementSet elements)
        {
            UIApplication app = commandData.Application;
            if (app.ActiveUIDocument == null)
            {
                message = "Open a model first.";
                return Result.Cancelled;
            }

            if (Current != null)
            {
                Current.Activate();     // one window only
                return Result.Succeeded;
            }

            // ExternalEvent must be created here, in a valid API context (done inside the window constructor).
            Current = new MonitorWindow(app, app.ActiveUIDocument.Document);
            Current.Show();             // modeless: Revit stays usable
            return Result.Succeeded;
        }
    }
}
