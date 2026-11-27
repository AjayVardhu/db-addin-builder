# Card 2 - One action, one undo

**Status:** From docs.

## Symptom

The user runs the tool on 200 elements, presses Ctrl+Z once and only the last element reverts. Or the Undo list shows 200 identical entries. Or a failure half way leaves the model partly changed.

## Wrong code AI usually writes

```csharp
foreach (Element door in doors)
{
    using (var t = new Transaction(doc, "Set mark"))   // one transaction per element
    {
        t.Start();
        door.get_Parameter(BuiltInParameter.ALL_MODEL_MARK).Set(next++.ToString());
        t.Commit();
    }
}
```

## Right pattern

Prefer a single transaction around the whole loop:

```csharp
using (var t = new Transaction(doc, "Renumber doors"))
{
    t.Start();
    foreach (Element door in doors)
        door.get_Parameter(BuiltInParameter.ALL_MODEL_MARK).Set(next++.ToString());
    t.Commit();
}
```

Use a `TransactionGroup` only when later steps need the earlier ones committed (for example create elements, then read their regenerated geometry):

```csharp
using (var tg = new TransactionGroup(doc, "Place and tag rooms"))
{
    tg.Start();
    try
    {
        using (var t1 = new Transaction(doc, "Place")) { t1.Start(); /* ... */ t1.Commit(); }
        using (var t2 = new Transaction(doc, "Tag"))   { t2.Start(); /* ... */ t2.Commit(); }
        tg.Assimilate();      // merges into ONE undo entry named "Place and tag rooms"
    }
    catch
    {
        tg.RollBack();        // nothing is left half done
        throw;
    }
}
```

pyRevit:

```python
from pyrevit import revit

with revit.Transaction("Renumber doors"):
    for door in doors:
        pass  # writes

with revit.TransactionGroup("Place and tag rooms"):
    with revit.Transaction("Place"):
        pass
    with revit.Transaction("Tag"):
        pass
```

Rules that go with it:

- Name the transaction with what the user did, in Revit terms: "Renumber doors", not "Transaction1" or the tool's name.
- Check `t.Commit()` returns `TransactionStatus.Committed`. A failure dialog can roll it back.
- Do the reading and validation before `Start()`. Keep the transaction short.
- Read-only commands open no transaction. In C#, mark them `[Transaction(TransactionMode.ReadOnly)]` when they never write.
- If the user cancels mid-run, roll back. Offer "keep what was done" only as an explicit choice.

## Verify (2 minutes)

1. Run the tool on 10 or more elements.
2. Open the Undo dropdown: exactly one new entry with a meaningful name.
3. Press Ctrl+Z once: every element returns to its old value.
