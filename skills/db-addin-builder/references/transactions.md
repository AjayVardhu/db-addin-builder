# Card 2 - One action, one undo

**Status:** Ran in Revit 2024 (pyRevit, one transaction: one named Undo entry, one Ctrl+Z reverts all). TransactionGroup and C#: from docs; C# compiles 2021-2027.

## Symptom

The user runs the tool on 200 elements, presses Ctrl+Z once and only the last element reverts. Or the Undo list shows 200 identical entries. Or a failure half way leaves the model partly changed.

## Why

Every committed `Transaction` is one entry in Revit's Undo list. A transaction per element makes one entry per element, and an error half way leaves the first half changed. One transaction around the whole job, or a `TransactionGroup` assimilated into one entry, gives the user one Undo for one action.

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
bool kept;
using (var t = new Transaction(doc, "Renumber doors"))
{
    t.Start();
    foreach (Element door in doors)
        door.get_Parameter(BuiltInParameter.ALL_MODEL_MARK).Set(next++.ToString());
    kept = t.Commit() == TransactionStatus.Committed;
}
// Report what changed only when kept is true; otherwise say "Nothing was changed."
```

To read geometry that the changes produce, call `doc.Regenerate()` inside the same transaction; that needs no group.

Use a `TransactionGroup` when the work is split into steps that each need their own committed transaction: helpers or library calls that open their own transaction, or a step whose warnings Revit must resolve before the next step starts. Accept the group only when every step was kept:

```csharp
using (var tg = new TransactionGroup(doc, "Place and tag rooms"))
{
    tg.Start();
    bool kept = false;
    try
    {
        // Each step opens its own Transaction and returns Commit() == TransactionStatus.Committed.
        if (PlaceRooms(doc) && TagRooms(doc))
            kept = tg.Assimilate() == TransactionStatus.Committed;   // ONE undo entry, "Place and tag rooms"
    }
    finally
    {
        if (!kept && tg.HasStarted() && !tg.HasEnded())
            tg.RollBack();    // a refused or failed step leaves nothing half done
    }
    // Report what changed only when kept is true.
}
```

pyRevit: open the transaction yourself, because the result matters. `with revit.Transaction(...)` commits on leaving the block but does not tell the script when Revit refuses the commit (pyRevit source, up to 7.1.0), so a tool written that way reports changes Revit did not keep. pyRevit 7.2.0 adds a `committed` property to read after the block (`with revit.Transaction("Renumber doors") as action:` and then `if action.committed:`). Use it only when every user has 7.2.0 or newer; an older pyRevit stops on it with an `AttributeError`. The pattern below works in all of them.

```python
from pyrevit import revit, DB, forms

doc = revit.doc
t = DB.Transaction(doc, "Renumber doors")
t.Start()
try:
    for door in doors:
        pass  # writes
    kept = t.Commit() == DB.TransactionStatus.Committed
except Exception:
    if t.HasStarted() and not t.HasEnded():
        t.RollBack()
    raise

if not kept:
    forms.alert("Nothing was changed. Revit did not keep the change.")
```

For several steps, use `DB.TransactionGroup` the same way and check that `Assimilate()` returns `TransactionStatus.Committed`.

Rules that go with it:

- Name the transaction with what the user did, in Revit terms: "Renumber doors", not "Transaction1" or the tool's name.
- Check `t.Commit()` returns `TransactionStatus.Committed`. A failure dialog can roll it back. Only then report what changed.
- Do the reading and validation before `Start()`. Keep the transaction short.
- Read-only commands open no transaction. In C#, mark them `[Transaction(TransactionMode.ReadOnly)]` when they never write.
- On a workshared model, borrow the elements before `Start()` (card 5). pyRevit's documentation reports that a change which borrows an element on the way clears the Undo history, so neither a roll back nor Ctrl+Z can be relied on.
- If the user cancels mid-run, roll back. Offer "keep what was done" only as an explicit choice.

## Beyond Undo: a way back after the Undo list is gone

Ctrl+Z only reaches back within the session. Reload Latest clears the Undo history, Synchronize with Central runs a Reload Latest, and closing the model clears it too. On a live project a layout or bulk-value tool is often judged the next day, after a sync. For those tools:

- Before the write, save what the tool is about to change: for each element its `UniqueId`, and the old value or position in plain data. Save `UniqueId`, never `ElementId` numbers (`IntegerValue` or `Value`): element id numbers can change in workset operations such as Synchronize with Central and in upgrades; `UniqueId` stays with the element.
- Keep the last run per model in the tool's own data folder (references/architecture.md A4 and A5), with the date, the user and the command.
- Offer "Restore last run" as its own command. It works like any write: show what it will put back and how many, skip elements that were deleted or changed again since (report them with the current value), one transaction, one Undo entry.
- A tool that only writes a few values the user can see in a schedule does not need this. A tool that moves viewports, renumbers sheets or rewrites hundreds of values on a workshared model does.

## Sources

- `Transaction.Start`, `Commit` and `RollBack` returning `TransactionStatus`; `TransactionGroup.Start` and `Assimilate`; `Document.Regenerate` (API reference 2026).
- Transactions, sub-transactions and transaction groups, and how they map to Undo: Revit API Developer's Guide, "Transactions".
- That Reload Latest clears the Undo history: Revit API Developer's Guide, "Workshared File Management"; `Document.SynchronizeWithCentral` "performs reload latest until the model in the current session is up to date" (API reference 2026). `Element.UniqueId`: "stable across upgrades and workset operations such as Save To Central, while the ElementId property may change" (API reference 2026).
- That pyRevit's `with revit.Transaction(...)` does not report a refused commit through 7.1.0: the pyRevit source of 4.8.16, 5.3.1, 6.5.5 and 7.1.0 (`pyrevit/revit/db/transaction.py`). The `committed` property: the same file at 7.2.0.

## Verify (2 minutes)

1. Run the tool on 10 or more elements.
2. Open the Undo dropdown: exactly one new entry with a meaningful name.
3. Press Ctrl+Z once: every element returns to its old value.
