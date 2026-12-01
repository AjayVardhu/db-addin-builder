# Card 10 - Speed: ask Revit for less

**Status:** From docs (Revit API Developer's Guide and API reference, Autodesk's The Building Coder blog where marked). Not measured in Revit by this project. C#: Compiles 2021-2027.

## Symptom

The tool is instant on the test model and takes minutes on the real one. Revit shows "Not Responding". Nothing is wrong with the logic; the code asks Revit for far more than it needs, or makes Revit update the whole model again and again.

## Why

Three habits cause most slow Revit tools:

1. **Reading the whole model and testing in code.** Revit can reject most elements without loading them. Autodesk's guide: quick filters work on a small record of each element, and elements a quick filter rejects are never expanded in memory. A test written in Python or C# runs only after Revit has loaded the element and handed it across.
2. **Searching the model inside a loop.** One search per element turns 5,000 doors into 5,000 searches.
3. **Regenerating inside a loop.** Each `doc.Regenerate()` makes Revit recalculate everything the changes so far affect. Committing a transaction regenerates as well, which is one more reason a transaction per element (card 2) is slow.

## Wrong code AI usually writes

```python
# 1. Every element in the model, then a test in Python
for el in DB.FilteredElementCollector(doc).WhereElementIsNotElementType().ToElements():
    if el.Category and el.Category.Name == "Doors":      # also breaks in another Revit language
        doors.append(el)

# 2. A model search for every door
for door in doors:
    levels = DB.FilteredElementCollector(doc).OfClass(DB.Level).ToElements()
    level = [l for l in levels if l.Id == door.LevelId][0]

# 3. Regenerate after every change
for door in doors:
    door.get_Parameter(DB.BuiltInParameter.INSTANCE_SILL_HEIGHT_PARAM).Set(0)
    doc.Regenerate()

# 4. No filter at all: Revit refuses with "The collector does not have a filter applied"
everything = DB.FilteredElementCollector(doc).ToElements()
```

## Right pattern - pyRevit

```python
from pyrevit import revit, DB

doc = revit.doc

# Say what you want. Category and class filters are quick filters.
doors = (DB.FilteredElementCollector(doc)
         .OfCategory(DB.BuiltInCategory.OST_Doors)
         .WhereElementIsNotElementType())

# Search once, look up many times.
levels = {}
for level in DB.FilteredElementCollector(doc).OfClass(DB.Level):
    levels[level.Id] = level

rows = []
for door in doors:                      # loop over the collector; no ToElements() needed to read
    level = levels.get(door.LevelId)
    rows.append((door.Id, level.Name if level else ""))
```

Only what the user can see: `DB.FilteredElementCollector(doc, doc.ActiveView.Id)` searches the elements visible in that view, which is usually what "the doors on this plan" means. It is normally a much smaller set, but working out what is visible has a cost of its own: measure.

## Right pattern - C#

```csharp
// Say what you want. Category and class filters are quick filters.
FilteredElementCollector doors = new FilteredElementCollector(doc)
    .OfCategory(BuiltInCategory.OST_Doors)
    .WhereElementIsNotElementType();

// Search once, look up many times.
var levels = new Dictionary<ElementId, Level>();
foreach (Element e in new FilteredElementCollector(doc).OfClass(typeof(Level)))
    levels[e.Id] = (Level)e;

// When the loop writes or deletes, take the ids first and loop over those.
ICollection<ElementId> doorIds = doors.ToElementIds();

bool kept;
using (var t = new Transaction(doc, "Reset door sill heights"))
{
    t.Start();
    foreach (ElementId id in doorIds)
    {
        Parameter sill = doc.GetElement(id).get_Parameter(BuiltInParameter.INSTANCE_SILL_HEIGHT_PARAM);
        if (sill != null && !sill.IsReadOnly) sill.Set(0.0);
    }
    kept = t.Commit() == TransactionStatus.Committed;   // regenerates once, here; report only if kept
}
```

Rules that go with it:

- **Filter in this order:** category or class first (`OfCategory`, `OfClass`, `WhereElementIsNotElementType`), then other Revit filters through `WherePasses`, and only then tests in your own code. The Building Coder (Autodesk) ranks them the same way: quick filters, slow filters, then .NET or Python post-processing as the slowest.
- **Never collect every element in the model** unless the tool truly is about every element. If it is, say so to the user and show progress (references/progress-cancel.md).
- **Do not create a collector inside a loop.** Collect once before the loop and build a dictionary keyed by `ElementId` (or by name, Mark, level).
- **Loop over the collector directly when only reading.** `ToElements()` and `ToElementIds()` build a complete list first; Autodesk's API team notes this takes extra time compared with direct iteration. Use them when you need a list to keep, to count, or to pass on.
- **When the loop changes or deletes elements, take `ToElementIds()` first** and loop over the ids. Changing the model while walking a live collector is not safe.
- **Need one element or a count?** `FirstElement()` and `GetElementCount()` stop Revit building a list.
- **Do not call `doc.Regenerate()` in a loop.** Make all the changes, then regenerate once, and only if the next lines read something the changes affect (the location or geometry of an element just created or moved). Committing the transaction regenerates by itself.
- **One transaction for the whole run** (card 2). It is also the fast way.
- **Measure before and after.** Time the run on the largest real model available and tell the user both numbers. Do not claim a speed-up that was not measured.
- A faster query changes nothing about the result. The count before and after the change must match.

The safety check reports these: `collector-no-filter`, `collector-whole-model`, `collector-in-loop`, `regenerate-in-loop`.

## Verify (5 minutes)

1. On the largest model available, note the time the tool takes and the count it reports.
2. Apply the pattern. Run again on the same model and the same selection.
3. The count is identical. The time is lower, and Revit does not show "Not Responding" (or the tool shows progress: card 6).
4. One Ctrl+Z still undoes the whole run.
