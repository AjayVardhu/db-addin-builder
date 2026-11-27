# Card 6 - Progress and Cancel on long runs

**Status:** pyRevit pattern: From docs. C# pattern: Untested.

## Symptom

On a large model the tool runs for minutes. Revit's title bar shows "Not Responding". The user assumes a crash, ends the process and loses unsaved work.

## Wrong code AI usually writes

- No feedback at all.
- `Task.Run` or a `BackgroundWorker` doing Revit API calls so the UI "stays responsive". This breaks rule 1 (API context) and corrupts or crashes.
- A progress bar that never repaints, because the UI thread is busy in the loop.

## Right pattern - pyRevit

```python
from pyrevit import forms, revit

total = len(elements)
done = 0
cancelled = False

with revit.Transaction("Update door data"):
    with forms.ProgressBar(title="Updating doors ({value} of {max_value})",
                           cancellable=True) as pb:
        for i, el in enumerate(elements):
            if pb.cancelled:
                cancelled = True
                break
            # ... write ...
            done += 1
            pb.update_progress(i + 1, total)
```

Decide what Cancel means and say it in the result. The safe default is to roll back everything; for that, create the `DB.Transaction` yourself and call `RollBack()` when cancelled instead of using the `with` block above.

## Right pattern - C#

The work must stay on Revit's thread, so the progress window is shown modeless and the loop lets it repaint at intervals.

```csharp
var progress = new ProgressWindow(total);            // small WPF window: bar, text, Cancel button
new System.Windows.Interop.WindowInteropHelper(progress).Owner = uiapp.MainWindowHandle;
progress.Show();

using (var t = new Transaction(doc, "Update door data"))
{
    t.Start();
    for (int i = 0; i < ids.Count; i++)
    {
        if (i % 25 == 0)                              // do not repaint on every element
        {
            progress.Report(i, total);
            Pump();
            if (progress.CancelRequested) break;
        }
        // ... write ...
    }

    if (progress.CancelRequested) t.RollBack();
    else t.Commit();
}
progress.Close();

static void Pump()
{
    System.Windows.Threading.Dispatcher.CurrentDispatcher.Invoke(
        System.Windows.Threading.DispatcherPriority.Background,
        new Action(delegate { }));
}
```

Rules that go with it:

- Show progress for anything over about 2 seconds. Show a count ("412 of 5,000"), not only a bar.
- Do the slow part smartly first: collect with filters (`FilteredElementCollector` with class, category and view filters) rather than looping over everything and testing in code. Often the best progress bar is a faster query.
- While the progress window is up, the user must not start another command. Keep it owned by Revit's main window and block re-entry.
- After Cancel, say exactly what state the model is in: "Cancelled. No doors were changed."

## Verify (2 minutes)

1. Run on at least 2,000 elements. The count advances and Revit does not show "Not Responding".
2. Click Cancel mid-run. The tool stops within a second or two.
3. Check the model: either nothing changed (roll back) or the result states how many were changed. Ctrl+Z behaves as card 2 requires.
