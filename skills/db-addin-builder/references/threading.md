# Card 1 - Modeless windows and the API context

**Status:** C# pattern: From docs. pyRevit pattern: Untested.

**Preview limitation:** Use the snippets to learn the dispatch pattern, not as a drop-in modeless writer. Before enabling Apply, pin the originating open document and intended targets, reject stale previews, do not let a second click replace an in-flight payload, and exercise document switch, close and Undo in Revit. If those guards are missing, keep the example write disabled on real models.

## Symptom

A floating window opens fine. Clicking Apply crashes Revit, throws "Starting a transaction from an external application running outside of API context is not permitted", or does nothing.

## Why

Revit's API is single-threaded and may be called only while Revit has handed control to the add-in. A modeless window's button click runs later, outside that hand-over.

## Wrong code AI usually writes

```csharp
private void Apply_Click(object sender, RoutedEventArgs e)
{
    using (var t = new Transaction(_doc, "Apply"))   // outside API context
    {
        t.Start();
        _element.get_Parameter(BuiltInParameter.ALL_MODEL_MARK).Set(MarkBox.Text);
        t.Commit();
    }
}
```

Also wrong: `Task.Run(() => ...Revit API...)`, `Dispatcher.BeginInvoke` into API calls, a `DispatcherTimer` that touches the document.

## Right pattern - C#

```csharp
public class ApplyHandler : IExternalEventHandler
{
    public Action<UIApplication> Work { get; set; }

    public void Execute(UIApplication app)
    {
        try { Work?.Invoke(app); }
        catch (Exception ex) { TaskDialog.Show("db.", ex.Message); }
        finally { Work = null; }
    }

    public string GetName() => "db. apply handler";
}

// Inside IExternalCommand.Execute (a valid API context):
var handler = new ApplyHandler();
var exEvent = ExternalEvent.Create(handler);      // must be created here, not in the window
var win = new EditorWindow(exEvent, handler);
new System.Windows.Interop.WindowInteropHelper(win).Owner =
    commandData.Application.MainWindowHandle;     // keeps the window above Revit
win.Show();
return Result.Succeeded;

// Inside the window:
private void Apply_Click(object sender, RoutedEventArgs e)
{
    string mark = MarkBox.Text;                    // read UI values now
    ElementId id = _selectedId;                    // ids, not Element objects
    _handler.Work = app =>
    {
        Document doc = app.ActiveUIDocument.Document;   // re-fetch every time
        Element el = doc.GetElement(id);
        if (el == null) return;
        using (var t = new Transaction(doc, "Set Mark"))
        {
            t.Start();
            el.get_Parameter(BuiltInParameter.ALL_MODEL_MARK)?.Set(mark);   // by id: works in any Revit language
            t.Commit();
        }
    };
    _exEvent.Raise();
}
```

Rules that go with it:

- `Raise()` returns at once; the work runs later. Disable Apply until the handler finishes, and update the window from the handler through the window's `Dispatcher`.
- The user can switch or close documents while the window is open. Re-fetch the document and check it is the expected one.
- Dispose the `ExternalEvent` when the window closes.
- Allow one instance of the window; bring the existing one forward if the command runs again.

## Right pattern - pyRevit (IronPython engine)

```python
from pyrevit import forms, revit, DB, UI

class ApplyHandler(UI.IExternalEventHandler):
    def __init__(self):
        self.work = None

    def Execute(self, uiapp):
        try:
            if self.work:
                self.work(uiapp)
        except Exception as ex:
            forms.alert(str(ex))
        finally:
            self.work = None

    def GetName(self):
        return "db. apply handler"


class EditorWindow(forms.WPFWindow):
    def __init__(self, xaml_file):
        forms.WPFWindow.__init__(self, xaml_file)
        self.handler = ApplyHandler()
        self.ex_event = UI.ExternalEvent.Create(self.handler)

    def apply_click(self, sender, args):
        mark = self.mark_tb.Text

        def work(uiapp):
            doc = uiapp.ActiveUIDocument.Document
            t = DB.Transaction(doc, "Set Mark")   # own transaction: see card 2
            t.Start()
            try:
                pass  # write here
                kept = t.Commit() == DB.TransactionStatus.Committed
            except Exception:
                if t.HasStarted() and not t.HasEnded():
                    t.RollBack()
                raise
            if not kept:
                forms.alert("Revit did not keep the change.")

        self.handler.work = work
        self.ex_event.Raise()


EditorWindow("ui.xaml").show()   # .show() is modeless, .show_dialog() is modal
```

If the tool does not need the user to work in Revit while it is open, use `show_dialog()` and skip all of this. Modal is simpler and safer.

## Verify (2 minutes)

1. Open the window, select a wall, click Apply. The value changes and Revit stays responsive.
2. With the window open, switch to another open project and click Apply. No crash; the tool either acts on the active document or says it cannot.
3. Close the document with the window open, click Apply. No crash.
