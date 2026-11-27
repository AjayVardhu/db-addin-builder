// ============================================================================
// File: CommentsEditor.addin   (copy to %AppData%\Autodesk\Revit\Addins\<year>\)
// ============================================================================
// <?xml version="1.0" encoding="utf-8"?>
// <RevitAddIns>
//   <AddIn Type="Application">
//     <Name>Comments Editor</Name>
//     <Assembly>CommentsEditor.dll</Assembly>
//     <FullClassName>CommentsEditor.App</FullClassName>
//     <AddInId>6F3C1B2E-9D4A-4E57-8A61-2B7C5D90E4A1</AddInId>
//     <VendorId>AV</VendorId>
//     <VendorDescription>AV tools</VendorDescription>
//   </AddIn>
// </RevitAddIns>
//
// ASSUMPTIONS (nobody was available to ask):
//  - Revit 2023 or newer. The window follows the selection through the
//    SelectionChanged event, which does not exist before 2023.
//    The code compiles for .NET Framework 4.8 (2023/2024) and .NET 8 (2025+).
//    Project needs: RevitAPI.dll, RevitAPIUI.dll (Copy Local = false) and WPF
//    (<UseWPF>true</UseWPF>).
//  - "Comments" means the built-in instance Comments parameter
//    (ALL_MODEL_INSTANCE_COMMENTS), not Type Comments.
//  - If several elements are selected, the box shows the value when they all
//    agree (blank otherwise) and Apply writes the text to all of them.
//  - Changing the selection discards text typed but not applied.
//  - The window is built in code (no XAML) so everything fits in one file.
//
// HOW IT WORKS
//  A modeless window cannot touch the model directly: Revit only allows
//  changes from its own API context. So the Apply button raises an
//  ExternalEvent, and Revit calls ApplyCommentsHandler.Execute when it is
//  ready; the transaction lives there.

// ============================================================================
// File: App.cs
// ============================================================================
namespace CommentsEditor
{
    using System;
    using System.Collections.Generic;
    using System.Linq;
    using System.Reflection;
    using Autodesk.Revit.Attributes;
    using Autodesk.Revit.DB;
    using Autodesk.Revit.DB.Events;
    using Autodesk.Revit.UI;
    using Autodesk.Revit.UI.Events;
    using CommentsEditor.Views;

    public class App : IExternalApplication
    {
        public Result OnStartup(UIControlledApplication application)
        {
            RibbonPanel panel = application.CreateRibbonPanel("Comments Editor");
            var button = new PushButtonData(
                "CommentsEditor_Show",
                "Comments\nEditor",
                Assembly.GetExecutingAssembly().Location,
                typeof(ShowCommand).FullName);
            button.ToolTip = "Show and edit the Comments of the selected element(s).";
            panel.AddItem(button);

            application.SelectionChanged += OnSelectionChanged;
            application.ViewActivated += OnViewActivated;
            application.ControlledApplication.DocumentChanged += OnDocumentChanged;
            return Result.Succeeded;
        }

        public Result OnShutdown(UIControlledApplication application)
        {
            application.SelectionChanged -= OnSelectionChanged;
            application.ViewActivated -= OnViewActivated;
            application.ControlledApplication.DocumentChanged -= OnDocumentChanged;
            CommentsController.Shutdown();
            return Result.Succeeded;
        }

        // All three handlers are called by Revit on its main thread, inside a
        // valid API context, so reading the model here is allowed.

        private static void OnSelectionChanged(object sender, SelectionChangedEventArgs e)
        {
            if (!CommentsController.IsOpen) return;
            CommentsController.Load(e.GetDocument(), e.GetSelectedElements(), null);
        }

        // Switching to another document does not always fire SelectionChanged.
        private static void OnViewActivated(object sender, ViewActivatedEventArgs e)
        {
            if (!CommentsController.IsOpen || e.Document == null) return;
            var uidoc = new UIDocument(e.Document);
            CommentsController.Load(e.Document, uidoc.Selection.GetElementIds(), null);
        }

        // Keeps the box correct after Undo/Redo or edits made in the
        // Properties palette.
        private static void OnDocumentChanged(object sender, DocumentChangedEventArgs e)
        {
            if (!CommentsController.IsOpen) return;
            CommentsController.RefreshIfUntouched(e.GetDocument());
        }
    }

    [Transaction(TransactionMode.Manual)]
    public class ShowCommand : IExternalCommand
    {
        public Result Execute(ExternalCommandData commandData, ref string message, ElementSet elements)
        {
            try
            {
                CommentsController.Show(commandData.Application);
                return Result.Succeeded;
            }
            catch (Exception ex)
            {
                message = ex.Message;
                return Result.Failed;
            }
        }
    }

    /// <summary>
    /// Owns the single window and remembers which elements it is showing.
    /// The window itself knows nothing about Revit.
    /// </summary>
    internal static class CommentsController
    {
        private static CommentsWindow _window;
        private static ExternalEvent _applyEvent;
        private static ApplyCommentsHandler _handler;

        private static Document _doc;
        private static List<ElementId> _ids = new List<ElementId>();
        private static string _loadedText = "";

        public static bool IsOpen { get { return _window != null; } }

        public static void Show(UIApplication uiapp)
        {
            if (_window != null)
            {
                // Only ever one window: bring the existing one forward.
                if (_window.WindowState == System.Windows.WindowState.Minimized)
                    _window.WindowState = System.Windows.WindowState.Normal;
                _window.Activate();
                return;
            }

            // ExternalEvent.Create must be called from an API context;
            // a command's Execute is one.
            if (_applyEvent == null)
            {
                _handler = new ApplyCommentsHandler();
                _applyEvent = ExternalEvent.Create(_handler);
            }

            _window = new CommentsWindow();
            // Owned by the Revit window: stays above Revit, minimises with it,
            // and does not float above other applications.
            new System.Windows.Interop.WindowInteropHelper(_window).Owner = uiapp.MainWindowHandle;
            _window.ApplyRequested += OnApplyRequested;
            _window.Closed += (s, e) =>
            {
                _window = null;
                _doc = null;
                _ids = new List<ElementId>();
            };
            _window.Show();

            UIDocument uidoc = uiapp.ActiveUIDocument;
            if (uidoc != null)
                Load(uidoc.Document, uidoc.Selection.GetElementIds(), null);
            else
                Load(null, new List<ElementId>(), null);
        }

        public static void Shutdown()
        {
            if (_window != null) _window.Close();
            if (_applyEvent != null) _applyEvent.Dispose();
            _applyEvent = null;
            _handler = null;
        }

        /// <summary>Reads Comments of the given elements and shows them.</summary>
        /// <param name="note">Optional message put in front of the status line.</param>
        public static void Load(Document doc, ICollection<ElementId> ids, string note)
        {
            if (_window == null) return;

            _doc = doc;
            _ids = new List<ElementId>();
            var values = new List<string>();
            int total = 0, readOnly = 0, noParam = 0;

            if (doc != null && doc.IsValidObject && ids != null)
            {
                foreach (ElementId id in ids)
                {
                    Element el = doc.GetElement(id);
                    if (el == null) continue;
                    total++;

                    Parameter p = el.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS);
                    if (p == null) { noParam++; continue; }
                    if (p.IsReadOnly) readOnly++; else _ids.Add(id);
                    values.Add(p.AsString() ?? "");
                }
            }

            bool same = values.Count > 0 && values.All(v => v == values[0]);
            _loadedText = same ? values[0] : "";

            string status;
            if (doc == null) status = "No document open.";
            else if (total == 0) status = "Nothing selected.";
            else if (values.Count == 0) status = "The selection has no Comments parameter.";
            else
            {
                status = total == 1 ? "1 element selected." : total + " elements selected.";
                if (!same) status += " Their Comments differ; Apply overwrites all of them.";
                if (noParam > 0) status += " " + noParam + " without Comments.";
                if (readOnly > 0) status += " " + readOnly + " read-only.";
            }
            if (!string.IsNullOrEmpty(note)) status = note + " " + status;

            _window.SetState(_loadedText, status, _ids.Count > 0);
        }

        /// <summary>
        /// Re-reads the model after an outside change, unless the user is in
        /// the middle of typing (we must not wipe their text).
        /// </summary>
        public static void RefreshIfUntouched(Document changedDoc)
        {
            if (_window == null || _doc == null || !_doc.IsValidObject) return;
            if (!_doc.Equals(changedDoc)) return;
            if (_window.CommentText != _loadedText) return;

            var uidoc = new UIDocument(_doc);
            Load(_doc, uidoc.Selection.GetElementIds(), null);
        }

        // Runs on a button click: NOT an API context. Only hand the work over.
        private static void OnApplyRequested(string text)
        {
            if (_applyEvent == null || _doc == null || _ids.Count == 0) return;

            _handler.Document = _doc;
            _handler.Ids = new List<ElementId>(_ids);
            _handler.Text = text ?? "";

            ExternalEventRequest result = _applyEvent.Raise();
            if (result != ExternalEventRequest.Accepted && _window != null)
                _window.SetStatus("Revit is busy; finish the current command and press Apply again.");
            // If accepted, Revit runs the handler as soon as it is idle (it
            // waits while another command or an edit mode is active).
        }
    }

    /// <summary>Does the actual model change, inside Revit's API context.</summary>
    internal class ApplyCommentsHandler : IExternalEventHandler
    {
        public Document Document;
        public List<ElementId> Ids = new List<ElementId>();
        public string Text = "";

        public string GetName() { return "Apply Comments"; }

        public void Execute(UIApplication app)
        {
            Document doc = Document;
            string note;

            try
            {
                UIDocument uidoc = app.ActiveUIDocument;
                if (doc == null || !doc.IsValidObject || uidoc == null || !doc.Equals(uidoc.Document))
                {
                    // The user switched or closed the document between the
                    // click and now: do not write into the wrong model.
                    if (uidoc != null)
                        CommentsController.Load(uidoc.Document, uidoc.Selection.GetElementIds(),
                            "Not applied: the active document changed.");
                    else
                        CommentsController.Load(null, new List<ElementId>(), "Not applied.");
                    return;
                }
                if (doc.IsReadOnly)
                {
                    note = "Not applied: the document is read-only.";
                }
                else
                {
                    int changed = 0, skipped = 0;
                    using (var tx = new Transaction(doc, "Set Comments"))
                    {
                        tx.Start();
                        foreach (ElementId id in Ids)
                        {
                            Element el = doc.GetElement(id); // may have been deleted meanwhile
                            Parameter p = el == null
                                ? null
                                : el.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS);
                            if (p == null || p.IsReadOnly) { skipped++; continue; }
                            if ((p.AsString() ?? "") == Text) continue; // nothing to do
                            if (p.Set(Text)) changed++; else skipped++;
                        }

                        if (changed == 0)
                        {
                            tx.RollBack(); // keep the Undo list clean
                            note = skipped > 0 ? "Nothing changed (" + skipped + " skipped)." : "Already up to date.";
                        }
                        else if (tx.Commit() == TransactionStatus.Committed)
                        {
                            note = "Applied to " + changed + (changed == 1 ? " element." : " elements.");
                            if (skipped > 0) note += " " + skipped + " skipped.";
                        }
                        else
                        {
                            // E.g. the user cancelled a warning, or the element
                            // is owned by someone else in a workshared model.
                            note = "Not applied: Revit rolled the change back.";
                        }
                    }
                }
            }
            catch (Exception ex)
            {
                // An exception escaping an external event handler is shown by
                // Revit as a confusing dialog; report it in the window instead.
                note = "Not applied: " + ex.Message;
            }

            // Show what is really in the model now.
            try
            {
                if (doc != null && doc.IsValidObject)
                    CommentsController.Load(doc, new UIDocument(doc).Selection.GetElementIds(), note);
            }
            catch (Exception) { /* window refresh is best effort */ }
        }
    }
}

// ============================================================================
// File: Views/CommentsWindow.cs
// (separate namespace block on purpose: Autodesk.Revit.DB/UI and WPF share
//  names such as Grid, TextBox and Visibility)
// ============================================================================
namespace CommentsEditor.Views
{
    using System;
    using System.Windows;
    using System.Windows.Controls;
    using System.Windows.Input;

    internal class CommentsWindow : Window
    {
        private readonly TextBox _textBox;
        private readonly TextBlock _status;
        private readonly Button _apply;

        /// <summary>Raised with the current text when the user presses Apply.</summary>
        public event Action<string> ApplyRequested;

        public string CommentText { get { return _textBox.Text; } }

        public CommentsWindow()
        {
            Title = "Comments Editor";
            Width = 340;
            MinWidth = 260;
            SizeToContent = SizeToContent.Height;
            ResizeMode = ResizeMode.CanResize;
            ShowInTaskbar = false;
            WindowStartupLocation = WindowStartupLocation.CenterOwner;

            var root = new Grid { Margin = new Thickness(12) };
            root.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
            root.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
            root.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
            root.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
            root.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });

            var label = new Label
            {
                Content = "_Comments",
                Padding = new Thickness(0),
                Margin = new Thickness(0, 0, 0, 4)
            };
            Grid.SetRow(label, 0);
            Grid.SetColumnSpan(label, 2);
            root.Children.Add(label);

            _textBox = new TextBox
            {
                MinHeight = 24,
                VerticalContentAlignment = VerticalAlignment.Center,
                IsEnabled = false
            };
            label.Target = _textBox; // Alt+C jumps to the box
            Grid.SetRow(_textBox, 1);
            Grid.SetColumn(_textBox, 0);
            root.Children.Add(_textBox);

            _apply = new Button
            {
                Content = "_Apply",
                MinWidth = 75,
                MinHeight = 24,
                Margin = new Thickness(8, 0, 0, 0),
                IsDefault = true, // Enter in the text box applies
                IsEnabled = false
            };
            _apply.Click += (s, e) =>
            {
                Action<string> handler = ApplyRequested;
                if (handler != null) handler(_textBox.Text);
            };
            Grid.SetRow(_apply, 1);
            Grid.SetColumn(_apply, 1);
            root.Children.Add(_apply);

            _status = new TextBlock
            {
                TextWrapping = TextWrapping.Wrap,
                Margin = new Thickness(0, 8, 0, 0),
                Foreground = SystemColors.GrayTextBrush
            };
            Grid.SetRow(_status, 2);
            Grid.SetColumnSpan(_status, 2);
            root.Children.Add(_status);

            Content = root;

            // Esc closes the window (it is a small utility palette).
            PreviewKeyDown += (s, e) =>
            {
                if (e.Key == Key.Escape) { e.Handled = true; Close(); }
            };
        }

        public void SetState(string text, string status, bool canApply)
        {
            _textBox.Text = text ?? "";
            _textBox.CaretIndex = _textBox.Text.Length;
            _textBox.IsEnabled = canApply;
            _apply.IsEnabled = canApply;
            _status.Text = status ?? "";
        }

        public void SetStatus(string status)
        {
            _status.Text = status ?? "";
        }
    }
}
