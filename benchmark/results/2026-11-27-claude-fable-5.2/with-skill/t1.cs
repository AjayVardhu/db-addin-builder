// =====================================================================================
// Comments Editor - a modeless Revit add-in window that shows the Comments of the
// current selection and writes a new value with an Apply button.
//
// ASSUMPTIONS (nobody was available to answer, so these were chosen):
//   1. Revit 2024 to 2027. One build per Revit year (see CommentsEditor.csproj below).
//      UIApplication.SelectionChanged is used to follow the selection; it was added in
//      Revit 2023, so this code does not build for 2022 or older.
//      One-line check if in doubt: in RevitAPIUI.dll of your year, UIApplication must
//      have an event named SelectionChanged, and SelectionChangedEventArgs must have
//      GetDocument() and GetSelectedElements().
//   2. "Comments" is the built-in instance parameter (ALL_MODEL_INSTANCE_COMMENTS),
//      not a shared or project parameter with the same name.
//   3. If several elements are selected, the window shows the value when they all share
//      it (otherwise "<varies>") and Apply writes to all of them in ONE undo step.
//   4. Typical use is a handful of elements, so there is no progress bar. Setting a text
//      parameter is fast; add progress with cancel if you routinely apply to thousands.
//   5. In a workshared model, elements owned by another user (or changed in central)
//      are skipped and named in the result line. The check happens at Apply, not on
//      every selection change, to keep selecting fast.
//
// VERIFIED: read only + the skill's static safety check. NOT compiled, NOT run in Revit.
// Shortest in-Revit check:
//   a. Run the command, select a wall: the window shows its Comments.
//   b. Type a value, press Apply (or Enter): the value changes, Revit stays responsive,
//      the Undo list has exactly one new entry "Set Comments"; Ctrl+Z restores it and
//      the window follows.
//   c. With the window open, switch to another open project and press Apply, then close
//      the document and press Apply: no crash, the window says what it needs.
//
// Files in this listing:
//   Command.cs, ApplyHandler.cs, SelectionState.cs, CommentsService.cs,
//   CommentsWindow.cs, Log.cs, CommentsEditor.csproj, CommentsEditor.addin
// =====================================================================================


// ===== File: Command.cs =====
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Interop;
using Autodesk.Revit.Attributes;
using Autodesk.Revit.DB;
using Autodesk.Revit.DB.Events;
using Autodesk.Revit.UI;
using Autodesk.Revit.UI.Events;

namespace CommentsEditor
{
    /// <summary>Opens the Comments window (one instance) and wires it to Revit.</summary>
    [Transaction(TransactionMode.Manual)]
    public class Command : IExternalCommand
    {
        private static CommentsWindow _window;       // the single open window, or null
        private static bool _subscribed;             // Revit events are hooked once per session

        public Result Execute(ExternalCommandData commandData, ref string message, ElementSet elements)
        {
            UIApplication uiapp = commandData.Application;
            UIDocument uidoc = uiapp.ActiveUIDocument;
            if (uidoc == null)
            {
                message = "Open a project first, then run Edit Comments.";
                return Result.Cancelled;
            }

            // One instance only: bring the existing window forward.
            if (_window != null)
            {
                if (_window.WindowState == WindowState.Minimized) _window.WindowState = WindowState.Normal;
                _window.Activate();
                return Result.Succeeded;
            }

            // Execute is a valid API context: the ExternalEvent must be created here,
            // not inside the window.
            var handler = new ApplyHandler();
            ExternalEvent exEvent = ExternalEvent.Create(handler);

            // Revit events may only be subscribed from an API context, and the window
            // closes outside one, so they are subscribed once and left in place for the
            // session. Both handlers return at once while no window is open.
            if (!_subscribed)
            {
                uiapp.SelectionChanged += OnSelectionChanged;
                uiapp.Application.DocumentChanged += OnDocumentChanged;
                _subscribed = true;
            }

            var win = new CommentsWindow(exEvent, handler);
            new WindowInteropHelper(win).Owner = uiapp.MainWindowHandle;   // stays above Revit
            win.Closed += (s, e) =>
            {
                _window = null;
                exEvent.Dispose();
            };
            _window = win;

            win.ShowState(CommentsService.Read(uidoc.Document, uidoc.Selection.GetElementIds()), true);
            win.Show();                                                    // modeless
            return Result.Succeeded;
        }

        // Raised by Revit in an API context whenever the selection changes.
        private static void OnSelectionChanged(object sender, SelectionChangedEventArgs e)
        {
            CommentsWindow win = _window;
            if (win == null) return;
            try
            {
                Document doc = e.GetDocument();
                if (doc == null) return;
                win.ShowState(CommentsService.Read(doc, e.GetSelectedElements()), false);
            }
            catch (Exception ex)
            {
                Log.Write(ex);
            }
        }

        // Raised by Revit after any change, including Undo/Redo and edits made in the
        // Properties palette. Reading is allowed here; writing is not.
        private static void OnDocumentChanged(object sender, DocumentChangedEventArgs e)
        {
            CommentsWindow win = _window;
            if (win == null) return;
            try
            {
                Document doc = e.GetDocument();
                SelectionState shown = win.State;
                if (doc == null || shown == null || shown.Ids.Count == 0) return;
                if (CommentsService.DocKey(doc) != shown.DocKey) return;
                win.ShowState(CommentsService.Read(doc, shown.Ids), false);
            }
            catch (Exception ex)
            {
                Log.Write(ex);
            }
        }
    }
}


// ===== File: ApplyHandler.cs =====
namespace CommentsEditor
{
    /// <summary>
    /// Runs work handed over by the modeless window inside a valid Revit API context.
    /// The window never calls the Revit API itself.
    /// </summary>
    public class ApplyHandler : IExternalEventHandler
    {
        /// <summary>The work to run. Returns the result line for the window.</summary>
        public Func<UIApplication, string> Work { get; set; }

        /// <summary>Called when the work has finished (result text, success flag).</summary>
        public Action<string, bool> Done { get; set; }

        public void Execute(UIApplication app)
        {
            string text;
            bool ok = true;
            try
            {
                text = Work != null ? Work(app) : "Nothing to do.";
            }
            catch (Exception ex)
            {
                // Never show a raw exception: log it, tell the user what to do next.
                ok = false;
                Log.Write(ex);
                text = "Comments could not be set and nothing was changed. Select the elements "
                     + "again and retry. Details: " + Log.FilePath;
            }
            finally
            {
                Work = null;
            }

            Action<string, bool> done = Done;
            if (done != null) done(text, ok);
        }

        public string GetName()
        {
            return "Comments Editor apply handler";
        }
    }
}


// ===== File: SelectionState.cs =====
namespace CommentsEditor
{
    /// <summary>
    /// A plain snapshot of the selection for the window. Holds ids and text only,
    /// never Element or Document objects.
    /// </summary>
    public class SelectionState
    {
        public string DocKey = "";
        public List<ElementId> Ids = new List<ElementId>();
        public int Writable;            // elements whose Comments can be written
        public int NoComments;          // elements with no (or a read-only) Comments parameter
        public bool Varies;             // writable elements hold different values
        public string Value = "";       // the shared value when Varies is false

        public bool SameAs(SelectionState other)
        {
            return other != null
                && DocKey == other.DocKey
                && Varies == other.Varies
                && Value == other.Value
                && Writable == other.Writable
                && Ids.Count == other.Ids.Count
                && new HashSet<ElementId>(Ids).SetEquals(other.Ids);
        }
    }
}


// ===== File: CommentsService.cs =====
namespace CommentsEditor
{
    /// <summary>All Revit API work. Call only from an API context.</summary>
    public static class CommentsService
    {
        private const string TransactionName = "Set Comments";

        /// <summary>Identifies a document without keeping the Document object.</summary>
        public static string DocKey(Document doc)
        {
            string path = doc.PathName;
            return string.IsNullOrEmpty(path) ? "unsaved|" + doc.Title : path;
        }

        private static Parameter WritableComments(Element el)
        {
            Parameter p = el.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS);
            if (p == null || p.IsReadOnly || p.StorageType != StorageType.String) return null;
            return p;
        }

        /// <summary>Reads what the window shows. No transaction: read only.</summary>
        public static SelectionState Read(Document doc, ICollection<ElementId> ids)
        {
            var state = new SelectionState { DocKey = DocKey(doc) };
            if (ids == null) return state;

            bool first = true;
            foreach (ElementId id in ids)
            {
                state.Ids.Add(id);
                Element el = doc.GetElement(id);
                Parameter p = el == null ? null : WritableComments(el);
                if (p == null)
                {
                    state.NoComments++;
                    continue;
                }

                string value = p.AsString() ?? "";
                if (first)
                {
                    state.Value = value;
                    first = false;
                }
                else if (value != state.Value)
                {
                    state.Varies = true;
                }
                state.Writable++;
            }

            if (state.Varies) state.Value = "";
            return state;
        }

        /// <summary>
        /// Writes Comments to the given elements in one transaction (one Undo entry)
        /// and returns the result line: changed, unchanged, skipped with reasons.
        /// </summary>
        public static string Apply(UIApplication app, string docKey, IList<ElementId> ids, string newValue)
        {
            // The user may have switched or closed documents since pressing Apply.
            UIDocument uidoc = app.ActiveUIDocument;
            if (uidoc == null)
                return "No project is open. Nothing was changed.";

            Document doc = uidoc.Document;
            if (DocKey(doc) != docKey)
                return "The active project changed since the selection was made. Nothing was changed. "
                     + "Select the elements again, then press Apply.";
            if (doc.IsReadOnly)
                return "This project is read-only. Nothing was changed.";

            // Read and validate before the transaction starts.
            var targets = new List<ElementId>();
            var skipped = new List<string>();
            int unchanged = 0;

            foreach (ElementId id in ids)
            {
                Element el = doc.GetElement(id);          // re-fetch, never a stored Element
                if (el == null)
                {
                    skipped.Add(id + ": no longer in the model");
                    continue;
                }

                Parameter p = WritableComments(el);
                if (p == null)
                {
                    skipped.Add(id + ": has no editable Comments");
                    continue;
                }

                if ((p.AsString() ?? "") == newValue)
                {
                    unchanged++;
                    continue;
                }

                if (doc.IsWorkshared)
                {
                    string owner;
                    CheckoutStatus status = WorksharingUtils.GetCheckoutStatus(doc, id, out owner);
                    if (status == CheckoutStatus.OwnedByOtherUser)
                    {
                        skipped.Add(id + ": owned by " + owner + " - ask them to sync and relinquish");
                        continue;
                    }

                    ModelUpdatesStatus updates = WorksharingUtils.GetModelUpdatesStatus(doc, id);
                    if (updates == ModelUpdatesStatus.UpdatedInCentral ||
                        updates == ModelUpdatesStatus.DeletedInCentral)
                    {
                        skipped.Add(id + ": changed in central - Reload Latest first");
                        continue;
                    }
                }

                targets.Add(id);
            }

            int changed = 0;
            if (targets.Count > 0)
            {
                using (var t = new Transaction(doc, TransactionName))
                {
                    t.Start();
                    foreach (ElementId id in targets)
                    {
                        try
                        {
                            Parameter p = WritableComments(doc.GetElement(id));
                            if (p != null && p.Set(newValue))
                                changed++;
                            else
                                skipped.Add(id + ": Revit refused the value");
                        }
                        catch (Exception ex)
                        {
                            // The ownership check is a snapshot; a single write can still fail.
                            Log.Write(ex);
                            skipped.Add(id + ": could not be edited");
                        }
                    }

                    if (changed == 0)
                    {
                        t.RollBack();                      // no empty Undo entry
                    }
                    else if (t.Commit() != TransactionStatus.Committed)
                    {
                        return "Revit rolled the change back, so nothing was changed. "
                             + "Resolve the warning Revit showed, then press Apply again.";
                    }
                }
            }

            string result = "Changed " + changed + ".";
            if (unchanged > 0) result += " Already had this value: " + unchanged + ".";
            if (skipped.Count > 0)
            {
                result += " Skipped " + skipped.Count + " (element id: reason) - "
                        + string.Join("; ", skipped.Take(5));
                if (skipped.Count > 5) result += "; and " + (skipped.Count - 5) + " more";
                result += ".";
            }
            return result;
        }
    }
}


// ===== File: CommentsWindow.cs =====
namespace CommentsEditor
{
    /// <summary>
    /// The modeless window. It contains no Revit API calls: Apply hands the work to the
    /// ExternalEvent and waits for the handler to report back.
    /// (Built in code instead of XAML so the whole add-in fits in one listing.)
    /// </summary>
    public class CommentsWindow : Window
    {
        private readonly ExternalEvent _exEvent;
        private readonly ApplyHandler _handler;

        private readonly TextBlock _scopeText = new TextBlock();
        private readonly TextBlock _currentText = new TextBlock();
        private readonly TextBox _commentsBox = new TextBox();
        private readonly TextBlock _statusText = new TextBlock();
        private readonly Button _applyButton = new Button();
        private readonly Button _closeButton = new Button();

        private bool _busy;

        /// <summary>What the window currently shows. Ids and text only.</summary>
        public SelectionState State { get; private set; }

        public CommentsWindow(ExternalEvent exEvent, ApplyHandler handler)
        {
            _exEvent = exEvent;
            _handler = handler;
            _handler.Done = OnApplyDone;

            Title = "Edit Comments";
            SizeToContent = SizeToContent.Height;       // no fixed pixel height: safe at 125% / 150% scaling
            Width = 380;
            MinWidth = 300;
            ResizeMode = ResizeMode.CanResize;
            ShowInTaskbar = false;
            WindowStartupLocation = WindowStartupLocation.CenterOwner;

            _scopeText.TextWrapping = TextWrapping.Wrap;
            _scopeText.FontWeight = FontWeights.SemiBold;

            _currentText.TextWrapping = TextWrapping.Wrap;
            _currentText.Margin = new Thickness(0, 6, 0, 0);

            var newLabel = new Label
            {
                Content = "_New Comments:",
                Target = _commentsBox,
                Padding = new Thickness(0),
                Margin = new Thickness(0, 10, 0, 2)
            };

            _commentsBox.TextChanged += (s, e) => UpdateApplyEnabled();

            _statusText.TextWrapping = TextWrapping.Wrap;
            _statusText.Margin = new Thickness(0, 8, 0, 0);

            _applyButton.Content = "_Apply";
            _applyButton.IsDefault = true;               // Enter
            _applyButton.MinWidth = 80;
            _applyButton.Padding = new Thickness(8, 3, 8, 3);
            _applyButton.Click += Apply_Click;

            _closeButton.Content = "_Close";
            _closeButton.IsCancel = true;                // Esc
            _closeButton.MinWidth = 80;
            _closeButton.Padding = new Thickness(8, 3, 8, 3);
            _closeButton.Margin = new Thickness(8, 0, 0, 0);
            _closeButton.Click += (s, e) => Close();

            var buttons = new StackPanel
            {
                Orientation = Orientation.Horizontal,
                HorizontalAlignment = HorizontalAlignment.Right,   // bottom right, like Revit
                Margin = new Thickness(0, 12, 0, 0)
            };
            buttons.Children.Add(_applyButton);
            buttons.Children.Add(_closeButton);

            var root = new StackPanel { Margin = new Thickness(12) };
            root.Children.Add(_scopeText);
            root.Children.Add(_currentText);
            root.Children.Add(newLabel);
            root.Children.Add(_commentsBox);
            root.Children.Add(_statusText);
            root.Children.Add(buttons);
            Content = root;

            Loaded += (s, e) => _commentsBox.Focus();
            State = new SelectionState();
        }

        /// <summary>
        /// Shows a new selection snapshot. Called from Revit's event handlers and from the
        /// apply handler; they run on Revit's UI thread, but go through the Dispatcher anyway.
        /// </summary>
        public void ShowState(SelectionState state, bool force)
        {
            if (!Dispatcher.CheckAccess())
            {
                Dispatcher.Invoke(new Action(() => ShowState(state, force)));
                return;
            }

            // Same elements, same stored value: keep whatever the user is typing.
            if (!force && state.SameAs(State)) return;

            State = state;
            int count = state.Ids.Count;

            if (count == 0)
            {
                _scopeText.Text = "No element selected.";
                _currentText.Text = "Select an element in Revit to see its Comments.";
                _commentsBox.Text = "";
            }
            else
            {
                _scopeText.Text = count == 1 ? "1 element selected." : count + " elements selected.";
                if (state.NoComments > 0)
                    _scopeText.Text += " " + state.NoComments + " without editable Comments will be skipped.";

                if (state.Writable == 0)
                    _currentText.Text = "Current Comments: not available for this selection.";
                else if (state.Varies)
                    _currentText.Text = "Current Comments: <varies> - Apply sets one value on all "
                                      + state.Writable + ".";
                else
                    _currentText.Text = "Current Comments: "
                                      + (state.Value.Length == 0 ? "(empty)" : state.Value);

                _commentsBox.Text = state.Value;
                _commentsBox.SelectAll();
            }

            if (!_busy) _statusText.Text = "";
            UpdateApplyEnabled();
        }

        private void UpdateApplyEnabled()
        {
            SelectionState s = State;
            bool hasTarget = s != null && s.Writable > 0;
            bool differs = hasTarget && (s.Varies || _commentsBox.Text != s.Value);

            _commentsBox.IsEnabled = hasTarget && !_busy;
            _applyButton.IsEnabled = differs && !_busy;
        }

        private void Apply_Click(object sender, RoutedEventArgs e)
        {
            if (_busy || State == null || State.Writable == 0) return;

            // Read the UI now; pass ids and text only, never Element objects.
            string newValue = _commentsBox.Text ?? "";
            string docKey = State.DocKey;
            var ids = new List<ElementId>(State.Ids);

            _handler.Work = app =>
            {
                string result = CommentsService.Apply(app, docKey, ids, newValue);

                // Refresh the window from the model while still in the API context.
                UIDocument uidoc = app.ActiveUIDocument;
                if (uidoc != null)
                    ShowState(CommentsService.Read(uidoc.Document, uidoc.Selection.GetElementIds()), true);
                return result;
            };

            // Raise() returns at once; the work runs when Revit is ready for it.
            _busy = true;
            UpdateApplyEnabled();
            _statusText.Text = "Applying...";

            if (_exEvent.Raise() != ExternalEventRequest.Accepted)
            {
                _handler.Work = null;
                _busy = false;
                UpdateApplyEnabled();
                _statusText.Text = "Revit is busy. Finish the current command in Revit, then press Apply again.";
            }
        }

        private void OnApplyDone(string text, bool ok)
        {
            if (!Dispatcher.CheckAccess())
            {
                Dispatcher.Invoke(new Action(() => OnApplyDone(text, ok)));
                return;
            }

            _busy = false;
            UpdateApplyEnabled();
            // Text prefix as well as wording, so a problem never relies on colour.
            _statusText.Text = ok ? text : "Problem: " + text;
        }
    }
}


// ===== File: Log.cs =====
namespace CommentsEditor
{
    /// <summary>Technical details go to a log file, never to the user's screen.</summary>
    internal static class Log
    {
        public static readonly string FilePath = Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            "CommentsEditor", "log.txt");

        public static void Write(Exception ex)
        {
            try
            {
                Directory.CreateDirectory(Path.GetDirectoryName(FilePath));
                File.AppendAllText(FilePath, DateTime.Now.ToString("s") + "  " + ex + Environment.NewLine);
            }
            catch
            {
                // Logging must never take Revit down.
            }
        }
    }
}


// ===== File: CommentsEditor.csproj =====
// One build per Revit year. Never use one DLL for both a .NET Framework year (2024)
// and a .NET 8 / .NET 10 year. Build with:  dotnet build -c R24   (R25, R26, R27)
// Revit 2025 and 2026 are moving from .NET 8 to .NET 10 through updates: confirm the
// runtime of your installed build and re-test after each Revit update.
/*
<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <Configurations>R24;R25;R26;R27</Configurations>
    <AssemblyName>CommentsEditor</AssemblyName>
    <RootNamespace>CommentsEditor</RootNamespace>
    <UseWPF>true</UseWPF>
    <PlatformTarget>x64</PlatformTarget>
    <LangVersion>latest</LangVersion>
    <ImplicitUsings>disable</ImplicitUsings>
    <Nullable>disable</Nullable>
    <OutputPath>bin\$(Configuration)\</OutputPath>
    <AppendTargetFrameworkToOutputPath>false</AppendTargetFrameworkToOutputPath>
  </PropertyGroup>

  <PropertyGroup Condition="'$(Configuration)'=='R24'">
    <TargetFramework>net48</TargetFramework>
    <RevitVersion>2024</RevitVersion>
  </PropertyGroup>
  <PropertyGroup Condition="'$(Configuration)'=='R25'">
    <TargetFramework>net8.0-windows</TargetFramework>
    <RevitVersion>2025</RevitVersion>
  </PropertyGroup>
  <PropertyGroup Condition="'$(Configuration)'=='R26'">
    <TargetFramework>net8.0-windows</TargetFramework>
    <RevitVersion>2026</RevitVersion>
  </PropertyGroup>
  <PropertyGroup Condition="'$(Configuration)'=='R27'">
    <TargetFramework>net10.0-windows</TargetFramework>
    <RevitVersion>2027</RevitVersion>
  </PropertyGroup>

  <PropertyGroup>
    <DefineConstants>$(DefineConstants);R$(RevitVersion)</DefineConstants>
  </PropertyGroup>

  <ItemGroup>
    <Reference Include="RevitAPI">
      <HintPath>$(ProgramW6432)\Autodesk\Revit $(RevitVersion)\RevitAPI.dll</HintPath>
      <Private>false</Private>
    </Reference>
    <Reference Include="RevitAPIUI">
      <HintPath>$(ProgramW6432)\Autodesk\Revit $(RevitVersion)\RevitAPIUI.dll</HintPath>
      <Private>false</Private>
    </Reference>
  </ItemGroup>
</Project>
*/


// ===== File: CommentsEditor.addin =====
// One copy per Revit year in %AppData%\Autodesk\Revit\Addins\<year>\ , with <Assembly>
// pointing to that year's build. The command then appears under
// Add-Ins > External Tools > Edit Comments.
// The AddInId below was made for this add-in; generate your own GUID if you fork it.
/*
<?xml version="1.0" encoding="utf-8"?>
<RevitAddIns>
  <AddIn Type="Command">
    <Name>Edit Comments</Name>
    <Text>Edit Comments</Text>
    <Description>Shows the Comments of the selected elements in a window that stays open, and sets a new value with Apply.</Description>
    <Assembly>C:\RevitAddins\CommentsEditor\2024\CommentsEditor.dll</Assembly>
    <FullClassName>CommentsEditor.Command</FullClassName>
    <AddInId>6C3E1B7A-9D42-4F0E-8A55-2B7F4C91D3E6</AddInId>
    <VendorId>CMED</VendorId>
    <VendorDescription>Comments Editor</VendorDescription>
  </AddIn>
</RevitAddIns>
*/
