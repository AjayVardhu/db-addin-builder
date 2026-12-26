# Card 6 - Progress and Cancel on long runs

**Status:** From docs (pyRevit source; Revit API reference 2026; sources below). C#: Compiles 2021-2027. The ready windows (`dbprogress.py`, `Progress.Run`): used outside Revit with real WPF on every push. Not yet run in Revit by this project.

## Symptom

On a large model the tool runs for minutes. Revit's title bar shows "Not Responding". The user assumes a crash, ends the process and loses unsaved work.

## Why

The Revit API runs on Revit's own thread, so a long job keeps that thread busy and Windows marks Revit as not responding. Moving the work to another thread is not allowed (card 1). The job stays on Revit's thread and gives the window a moment to repaint and to read the Cancel button between items.

## Wrong code AI usually writes

- No feedback at all.
- `Task.Run` or a `BackgroundWorker` doing Revit API calls so the UI "stays responsive". This breaks rule 1 (API context) and corrupts or crashes.
- A progress bar that never repaints, because the UI thread is busy in the loop.

## Ready to use: one call

Both starters bring a progress window that already does what this card asks. Use it before writing your own.

```python
import dbprogress                       # lib/dbprogress.py

t = DB.Transaction(doc, "Update door data")
t.Start()
try:
    finished = dbprogress.run("Updating doors", doors, write_one, noun="door")   # write_one(door): your change
    if not finished:
        t.RollBack()
    kept = finished and t.Commit() == DB.TransactionStatus.Committed
except Exception:
    if t.HasStarted() and not t.HasEnded():
        t.RollBack()
    raise
```

C#: `bool finished = Progress.Run(commandData.Application.MainWindowHandle, "Updating doors", doorIds, WriteOne, "door");` in the same place (`Screens.cs` in the starter).

It returns true when every element was done and false when the user cancelled. An error in the work closes the window and comes out of the call. The first second runs with no window. Then the window is **modal and does the work itself**: `ShowDialog` disables Revit's own window and enables it again when it closes, so nothing can be clicked in Revit while the transaction is open, and no Windows call is needed. It repaints about ten times a second, not for every element. For a job that only reads, pass `note="The model is not changed."`.

The two patterns below are for when you need the parts, or pyRevit's own bar.

## Right pattern - pyRevit

```python
from pyrevit import forms, revit, DB

doc = revit.doc
total = len(elements)
done = 0
cancelled = False

t = DB.Transaction(doc, "Update door data")   # own transaction, so Cancel can roll back
t.Start()
try:
    with forms.ProgressBar(title="Updating doors ({value} of {max_value})",
                           cancellable=True) as pb:
        for i, el in enumerate(elements):
            if pb.cancelled:
                cancelled = True
                break
            # ... write ...
            done += 1
            pb.update_progress(i + 1, total)
    if cancelled:
        t.RollBack()
        done = 0
    elif t.Commit() != DB.TransactionStatus.Committed:
        done = 0
except Exception:
    if t.HasStarted() and not t.HasEnded():
        t.RollBack()
    raise
```

pyRevit's bar is not modal and leaves Revit's window enabled, so tell the user not to click in Revit during the run, or use `dbprogress.run`.

Cancel here rolls back everything, which is the safe default: the result can say "Cancelled. No doors were changed." Do not put the loop in a `with revit.Transaction(...)` block and `break` out of it: that commits the part already done. Keep partial work only as an explicit choice the user made, and then state the count.

## Right pattern - C#

The work must stay on Revit's thread, so the progress window is shown modeless and the loop lets it repaint at intervals.

```csharp
var progress = new ProgressWindow(total);            // small WPF window: bar, count, Cancel button
IntPtr revitWindow = uiapp.MainWindowHandle;
new System.Windows.Interop.WindowInteropHelper(progress).Owner = revitWindow;
bool cancelled = false, kept = false;
try
{
    EnableWindow(revitWindow, false);                // Revit's ribbon and views take no clicks during the run
    progress.Show();
    using (var t = new Transaction(doc, "Update door data"))
    {
        t.Start();
        for (int i = 0; i < ids.Count; i++)
        {
            if (i % 25 == 0)                         // do not repaint on every element
            {
                progress.Report(i, total);
                Pump();
                if (progress.CancelRequested) { cancelled = true; break; }
            }
            // ... write ...
        }
        if (cancelled) t.RollBack();
        else kept = t.Commit() == TransactionStatus.Committed;
    }
}
finally
{
    EnableWindow(revitWindow, true);                 // always, also when an exception leaves the loop
    progress.Close();
}
// Report: cancelled -> "Cancelled. No doors were changed."  not kept -> "Nothing was changed. Revit did
// not keep the change."  kept -> the counts (card 2: count only after Committed).

[System.Runtime.InteropServices.DllImport("user32.dll")]
static extern bool EnableWindow(IntPtr hWnd, bool enable);

static void Pump()
{
    System.Windows.Threading.Dispatcher.CurrentDispatcher.Invoke(
        System.Windows.Threading.DispatcherPriority.Background,
        new Action(delegate { }));
}
```

`Pump()` lets Windows process every waiting message on Revit's thread, not only the progress window's: without the disabled main window, the user could click a ribbon button, switch views or close the project in the middle of an open transaction. Keep the three parts together: Revit's window disabled before the loop, the pump only inside the command's own `Execute`, and `finally` that enables Revit's window and closes the progress window whatever happens. A modal dialog does the same disabling; this pattern makes it explicit because the work runs while the window is up.

Rules that go with it:

- Show progress for anything over about 2 seconds. Show a count ("412 of 5,000"), not only a bar.
- Do the slow part smartly first: collect with filters (`FilteredElementCollector` with class, category and view filters) rather than looping over everything and testing in code: references/speed.md. Often the best progress bar is a faster query.
- While the progress window is up, the user must not start another command. Keep it owned by Revit's main window, disable Revit's main window for the run (C# above) and enable it again in `finally`.
- After Cancel, say exactly what state the model is in: "Cancelled. No doors were changed."

## Sources

- pyRevit `forms.ProgressBar(title=..., cancellable=True)`, `update_progress(value, max_value)` and the `cancelled` attribute: the pyRevit source of 4.8.16 and 7.1.0 (`pyrevit/forms`).
- `UIApplication.MainWindowHandle` for the owner and disabling Revit's main window while the C# progress window pumps messages; `System.Windows.Threading.Dispatcher` with `DispatcherPriority.Background` for the repaint (API reference 2026; .NET documentation).

- `Window.ShowDialog` disables the other windows of its thread and enables them again on closing: the WPF source (`Window.cs`, `EnableThreadWindows`). pyRevit's bar opens with `Show()`: `TemplatePromptBar.__enter__` in the source of 7.1.0.

## Verify (2 minutes)

1. Run on at least 2,000 elements. The count advances and Revit does not show "Not Responding".
2. Click Cancel mid-run. The tool stops within a second or two.
3. Check the model: either nothing changed (roll back) or the result states how many were changed. Ctrl+Z behaves as card 2 requires.
