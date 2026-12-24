// A window that stays open while the user works in Revit (card 1).
// A button in such a window must NOT call the Revit API itself: Revit crashes or refuses.
// The click hands the work to Revit through an ExternalEvent, and Revit runs it when it is ready.
using System;
using System.Collections.Generic;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Interop;
using Autodesk.Revit.Attributes;
using Autodesk.Revit.DB;
using Autodesk.Revit.UI;
// WPF and the Revit API both have a class called TextBox. Say which one this file means,
// or the build stops with error CS0104 (ambiguous reference).
using TextBox = System.Windows.Controls.TextBox;

namespace DbStarter
{
    /// <summary>Runs one piece of work inside Revit's own turn. Created inside a command.</summary>
    public class ApplyHandler : IExternalEventHandler
    {
        /// <summary>The work to do; it returns the text to show the user. Set it, then raise the event.</summary>
        public Func<UIApplication, string> Work { get; set; }

        /// <summary>Called with the result text when the work has finished.</summary>
        public Action<string> Done { get; set; }

        public void Execute(UIApplication app)
        {
            string result = "";
            try { if (Work != null) result = Work(app); }
            catch (Exception)               // never show raw exception text (always-on rule 7)
            { result = "Nothing was changed. The edit stopped before it finished. Check the selection and try again."; }
            finally { Work = null; }
            if (Done != null) Done(result);
        }

        public string GetName() { return "DbStarter apply handler"; }
    }

    [Transaction(TransactionMode.Manual)]
    public class ModelessCommand : IExternalCommand
    {
        private static EditorWindow _open;      // the window only; never a Document or an Element

        public Result Execute(ExternalCommandData commandData, ref string message, ElementSet elements)
        {
            if (_open != null)                  // one window: bring it forward instead of opening another
            {
                if (_open.WindowState == WindowState.Minimized) _open.WindowState = WindowState.Normal;
                _open.Activate();
                return Result.Succeeded;
            }

            var handler = new ApplyHandler();
            ExternalEvent exEvent = ExternalEvent.Create(handler);      // must be created here, in a command

            var window = new EditorWindow(exEvent, handler);
            new WindowInteropHelper(window).Owner = commandData.Application.MainWindowHandle;   // stays above Revit
            window.Closed += delegate
            {
                handler.Work = null;            // a queued Apply must not run after the window has closed
                handler.Done = null;
                exEvent.Dispose();
                _open = null;
            };
            _open = window;
            window.Show();
            return Result.Succeeded;
        }
    }

    public class EditorWindow : Window
    {
        private readonly ExternalEvent _exEvent;
        private readonly ApplyHandler _handler;
        private readonly TextBox _text = new TextBox { Margin = new Thickness(0, 4, 0, 8) };
        private readonly Button _apply = new Button { Content = "Apply to selection", IsDefault = true };
        private readonly TextBlock _status = new TextBlock { TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 8, 0, 0) };

        private bool _closed;

        public EditorWindow(ExternalEvent exEvent, ApplyHandler handler)
        {
            _exEvent = exEvent;
            _handler = handler;

            Title = "Comment Editor";
            Width = 360;
            SizeToContent = SizeToContent.Height;
            ResizeMode = ResizeMode.NoResize;
            ShowInTaskbar = false;

            var close = new Button { Content = "Close", MinWidth = 80, IsCancel = true, Margin = new Thickness(8, 0, 0, 0) };
            close.Click += delegate { Close(); };       // Esc closes and changes nothing
            _apply.Click += ApplyClick;
            Loaded += delegate { _text.Focus(); };
            Closed += delegate { _closed = true; };

            var buttons = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right };
            buttons.Children.Add(_apply);
            buttons.Children.Add(close);

            var panel = new StackPanel { Margin = new Thickness(16) };
            panel.Children.Add(new TextBlock { Text = "Comments for the selected elements" });
            panel.Children.Add(_text);
            panel.Children.Add(buttons);
            panel.Children.Add(_status);
            Content = panel;

            Theme.Apply(this);                          // Revit's light or dark look; no colours in this file
            _apply.SetResourceReference(StyleProperty, "Db.Primary");      // the one main action
            _status.SetResourceReference(StyleProperty, "Db.Support");
        }

        private void ApplyClick(object sender, RoutedEventArgs e)
        {
            string value = _text.Text;              // read the window now; no Revit calls here
            _apply.IsEnabled = false;               // until Revit has done the work
            _status.Text = "Waiting for Revit...";

            _handler.Done = result =>
            {
                if (_closed) return;                // the window was closed while Revit was busy
                _status.Text = result;              // Revit runs the handler on the window's own thread
                _apply.IsEnabled = true;
            };
            _handler.Work = app => SetComments(app, value);
            if (_exEvent.Raise() != ExternalEventRequest.Accepted)
            {
                _handler.Work = null;
                _status.Text = "Revit is busy. Finish what is open in Revit, then click Apply again.";
                _apply.IsEnabled = true;
            }
        }

        /// <summary>Runs inside Revit's turn. Takes the document fresh each time: the user may have switched.</summary>
        private static string SetComments(UIApplication app, string value)
        {
            UIDocument uidoc = app.ActiveUIDocument;
            if (uidoc == null) return "No project is open. Nothing was changed.";
            Document doc = uidoc.Document;

            ICollection<ElementId> ids = uidoc.Selection.GetElementIds();
            if (ids.Count == 0) return "Nothing is selected. Nothing was changed.";

            int changed = 0, skipped = 0;
            using (var t = new Transaction(doc, "Set Comments on elements"))
            {
                t.Start();
                foreach (ElementId id in ids)
                {
                    Parameter p = doc.GetElement(id).get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS);
                    bool can = p != null && !p.IsReadOnly && Tools.WorksharingReason(doc, id) == null;
                    if (can && p.Set(value)) changed++;
                    else skipped++;
                }
                if (t.Commit() != TransactionStatus.Committed)
                    return "Nothing was changed. Revit did not keep the change.";
            }
            return "Changed: " + changed + "   Skipped: " + skipped +
                   (skipped > 0 ? " (no Comments, read-only, or owned by someone else)" : "") + "   in " + doc.Title;
        }
    }
}
