# Card 4 - Warnings during batch writes

**Status:** From docs (Revit API reference 2026 and Developer's Guide; sources below). C#: Compiles 2021-2027. Not yet run in Revit by this project.

## Symptom

A batch tool makes Revit show the same warning dialog dozens of times ("Elements have duplicate Mark values", "Highlighted walls overlap"). The user has to click OK each time, or the run stops in the middle.

## Why

Revit checks the model when a transaction commits and posts warnings and errors. With no handler, every warning becomes a dialog for the user. Warnings are not exceptions, so a `try/catch` never sees them. A failures preprocessor registered on the transaction sees each one before Revit shows it, can dismiss a warning and keep a record of it, and leaves real errors for the user.

## Wrong code AI usually writes

A plain transaction with nothing registered for failures, or a `try/catch` around `Commit()` - which does not catch Revit warnings, because warnings are not exceptions.

## Right pattern - C#

```csharp
public class WarningCollector : IFailuresPreprocessor
{
    public List<string> Warnings { get; } = new List<string>();

    public FailureProcessingResult PreprocessFailures(FailuresAccessor accessor)
    {
        foreach (FailureMessageAccessor f in accessor.GetFailureMessages())
        {
            if (f.GetSeverity() == FailureSeverity.Warning)
            {
                Warnings.Add(f.GetDescriptionText());
                accessor.DeleteWarning(f);          // dismiss the dialog, keep the record
            }
            // Errors are left alone on purpose: Revit shows them and the user decides.
        }
        return FailureProcessingResult.Continue;
    }
}

var collector = new WarningCollector();
using (var t = new Transaction(doc, "Renumber doors"))
{
    t.Start();
    FailureHandlingOptions opts = t.GetFailureHandlingOptions();
    opts.SetFailuresPreprocessor(collector);
    t.SetFailureHandlingOptions(opts);

    // ... writes ...

    if (t.Commit() != TransactionStatus.Committed)
    {
        // rolled back: tell the user nothing was changed
    }
}
// After: report collector.Warnings grouped by text with counts.
```

pyRevit (IronPython): implement the same interface in a Python class and set it on a `DB.Transaction` you create yourself, since you need the transaction object for `GetFailureHandlingOptions()`.

```python
class WarningCollector(DB.IFailuresPreprocessor):
    def __init__(self):
        self.warnings = []

    def PreprocessFailures(self, accessor):
        for f in accessor.GetFailureMessages():
            if f.GetSeverity() == DB.FailureSeverity.Warning:
                self.warnings.append(f.GetDescriptionText())
                accessor.DeleteWarning(f)
        return DB.FailureProcessingResult.Continue
```

Rules that go with it:

- Suppressing a dialog is not the same as hiding the problem. Always show the collected warnings in the result, grouped: "Duplicate Mark values: 14".
- Never auto-resolve errors (for example by deleting elements) unless the user asked for exactly that.
- Better still, prevent the warning: check for duplicate marks before writing and tell the user up front.

## Right pattern - pyRevit (IronPython 2.7)

```python
from pyrevit import revit, DB, forms

doc = revit.doc


class WarningCollector(DB.IFailuresPreprocessor):
    def __init__(self):
        self.warnings = []

    def PreprocessFailures(self, accessor):
        for failure in accessor.GetFailureMessages():
            if failure.GetSeverity() == DB.FailureSeverity.Warning:
                self.warnings.append(failure.GetDescriptionText())
                accessor.DeleteWarning(failure)      # dismiss the dialog, keep the record
            # errors are left for Revit to show; the user decides
        return DB.FailureProcessingResult.Continue


collector = WarningCollector()
t = DB.Transaction(doc, "Renumber doors")
t.Start()
options = t.GetFailureHandlingOptions()
options.SetFailuresPreprocessor(collector)
t.SetFailureHandlingOptions(options)
try:
    pass  # writes
    kept = t.Commit() == DB.TransactionStatus.Committed
except Exception:
    if t.HasStarted() and not t.HasEnded():
        t.RollBack()
    raise

counts = {}
for text in collector.warnings:
    counts[text] = counts.get(text, 0) + 1
lines = ["{} x {}".format(n, text) for text, n in sorted(counts.items(), key=lambda item: -item[1])]
if kept and lines:
    forms.alert("Done, with warnings Revit recorded:\n" + "\n".join(lines))
```

## Sources

- `IFailuresPreprocessor.PreprocessFailures`, `FailuresAccessor.GetFailureMessages` and `DeleteWarning`, `FailureMessageAccessor.GetSeverity` and `GetDescriptionText`, `Transaction.GetFailureHandlingOptions` / `SetFailureHandlingOptions`, `FailureHandlingOptions.SetFailuresPreprocessor`, `FailureProcessingResult` (API reference 2026).
- How Revit posts and resolves warnings and errors at commit: Revit API Developer's Guide, "Failure Posting and Handling".

## Verify (2 minutes)

1. Run the tool so that it produces a known warning, for example give two doors the same Mark.
2. No Revit warning dialog appears during the run.
3. The tool's result lists the warning text and how many times it occurred.
4. Open Manage > Review Warnings and note whether the warning is listed there. Do not rely on it: a warning deleted by the preprocessor is removed from failure processing at once and may not be kept in that list. This is why the tool's own result must list every collected warning.
