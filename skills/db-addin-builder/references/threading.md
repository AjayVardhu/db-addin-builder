# Card 1 - Modeless windows and the API context

**Status:** From docs (Revit API reference 2026 and Developer's Guide; sources below). C#: Compiles 2021-2027. pyRevit: the window's logic runs outside Revit with stand-ins (`tests/test_modeless.py`). Not yet run in Revit by this project; test T4 in revit-tests/TEST-SESSION.md is written for it. A window that stays docked in Revit's frame follows references/docked-panels.md (card 15).

**Guards for a window that writes:** the external event alone stops the crash; these stop wrong edits. Tie the work to the document and elements the user saw, and refuse to write if the user has switched to another model. Recheck the values just before writing and refuse a stale preview. Let only one Apply run at a time; a second click must not replace the first. Before handing the tool over, check switching models, closing the window and Ctrl+Z in Revit.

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

## Right pattern - C# (an edit to a previously shown Mark)

In the launch command, create the handler and `ExternalEvent` in Revit's API context. Read the selected element and its Mark there and pass the opening `Document`, the element's `UniqueId` and the displayed value to the window. Set its owner to Revit's main window and call `Show()`. The dialog shows the target; it does not follow the active project. The following are excerpts for the handler and the window:

```csharp
public sealed class ApplyHandler : IExternalEventHandler
{
    public Func<UIApplication, string> Work;
    public Action<string> Done;

    public void Execute(UIApplication app)
    {
        if (Work == null) return;
        string result = "Could not apply. Check the model before retrying.";
        try { result = Work(app); }
        catch (Exception) { /* Log an approved diagnostic, not raw text in the UI. */ }
        finally { Work = null; }
        Done?.Invoke(result);
    }

    public string GetName() => "Apply Mark";
}

// Window fields _sourceDoc, _elementUid and _shownMark are initialized at launch.
// Closed handler sets _closed and cancels queued work; see lifetime notes below.
private void Apply_Click(object sender, RoutedEventArgs e)
{
    if (_closed || _handler.Work != null) return;
    var proposed = MarkBox.Text;
    var expected = _shownMark;
    var source = _sourceDoc;
    var uid = _elementUid;
    ApplyButton.IsEnabled = false;
    _handler.Work = app =>
    {
        if (_closed) return "The window closed. Nothing changed.";
        var doc = app.ActiveUIDocument?.Document;
        if (doc == null || !source.IsValidObject || !source.Equals(doc))
            return "Return to the original model. Nothing changed.";
        var element = doc.GetElement(uid);
        var mark = element?.get_Parameter(BuiltInParameter.ALL_MODEL_MARK);
        if (mark == null || mark.IsReadOnly || mark.StorageType != StorageType.String)
            return "Mark is no longer editable. Nothing changed.";
        if ((mark.AsString() ?? "") != expected)
            return "Mark changed since preview. Refresh and review it again.";
        if (proposed == expected) return "No change was needed.";

        using (var t = new Transaction(doc, "Set Mark"))
        {
            if (t.Start() != TransactionStatus.Started) return "Revit did not start the edit.";
            if (!mark.Set(proposed))
            {
                t.RollBack();
                return "Revit refused the change.";
            }
            var status = t.Commit();
            if (status == TransactionStatus.Pending) return "Revit is resolving the edit. Recheck Mark.";
            if (status != TransactionStatus.Committed) return "Revit did not keep the edit.";
            _shownMark = proposed;  // refresh the known baseline only after commit
            return "Mark updated.";
        }
    };

    try
    {
        if (_exEvent.Raise() == ExternalEventRequest.Accepted) return;
    }
    catch (Exception) { /* Re-enable retry; the request did not start. */ }
    _handler.Work = null;
    ApplyButton.IsEnabled = true;
    StatusText.Text = "Revit could not accept Apply. Try again when it is ready.";
}
```

Wire `Done` to show the result and re-enable Apply only if the window is open, marshaling to its Dispatcher if needed. On close, clear any queued payload before disposing the event. A late callback must not write or touch closed UI. Create one window instance per intended scope; bring an existing window forward rather than opening another. For workshared models follow card 5.

## Right pattern - pyRevit (IronPython engine)

Declare persistence in the button's **bundle.yaml**, not only as a Python global. Bundles with YAML can cause an inline declaration to be ignored. For real modeless tools, verify that the running command resolved persistence; if unknown or off, do not start a modeless writer. Use a safe modal path instead if appropriate. T4 deliberately includes an off variant only for a disposable model.

```yaml
engine:
  persistent: true
```

Use the same one-in-flight pattern. This is the UI portion; create the ExternalEvent while handling the ribbon command and wire its handler to consume the captured payload once. `Execute` owns all Revit reads and writes, clears the slot in `finally`, and re-enables the button if the window is still open.

```python
def apply_click(self, sender, args):
    if self.closed or self.handler.pending is not None:
        return
    self.handler.pending = self.value_tb.Text
    self.apply_btn.IsEnabled = False
    try:
        if self.ex_event.Raise() == UI.ExternalEventRequest.Accepted:
            return
    except Exception:
        pass
    self.handler.pending = None
    self.apply_btn.IsEnabled = True
    self.status_tb.Text = "Revit did not accept Apply. Try again."
```

The complete button is `assets/pyrevit/modeless_script.py` with `assets/pyrevit/modeless_ui.xaml`: copy them into a button folder as `script.py` and `ui.xaml`, with the `bundle.yaml` above. It refuses to open when the persistent engine did not take effect, guards the opening document, lets one Apply run at a time, cancels a queued Apply on close and skips elements owned by other users. It applies to the selection **when Revit starts Apply** in the original model. That is not the same contract as editing a previously displayed element. For a tool with a preview, freeze the preview's document, element IDs and relevant values and recheck them before the transaction, as in the C# excerpt. Never substitute the latest selection for an approved preview.

If the user does not need to work in Revit while the window is open, use a modal dialog and avoid this event/engine machinery.

## Sources

- `ExternalEvent.Create`, `ExternalEvent.Raise` returning `ExternalEventRequest`, `IExternalEventHandler.Execute` and `GetName` (API reference 2026).
- Modeless dialogs reach the API through the `Idling` event or an `ExternalEvent`: Revit API Developer's Guide, "External Events" and "Dockable Dialog Panes".
- That pyRevit needs a persistent engine for a window that outlives its script: the pyRevit source, read for `tests/test_modeless.py` and the starter `assets/pyrevit/modeless_script.py`.

## Verify on disposable models

1. Open two saved synthetic models with overlapping element IDs. Preview A, then switch to B before Apply executes. Neither model changes and no Undo entry appears. Closing A or reopening it must also invalidate the old window.
2. Return to A in a new window. Preview original value A, enter B, then change the model value to C before applying. C survives and the tool requests a fresh review.
3. Queue FIRST, attempt SECOND while pending, and dispatch. FIRST alone can be committed. A rejected raise creates no edit and allows retry; closing a queued window cancels its work. One successful Apply adds one Undo entry.
4. For the packaged pyRevit comparison follow T4 in `revit-tests/TEST-SESSION.md`. Record the resolved engine flag, not the declaration.
