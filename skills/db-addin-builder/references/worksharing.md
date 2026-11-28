# Card 5 - Workshared models: elements owned by someone else

**Status:** From docs.

## Symptom

On a workshared model the tool stops with "Can't edit the element until [user] resaves the element to central", or it changes some elements and silently misses the rest. The user finds out days later.

## Wrong code AI usually writes

Code that assumes every element can be edited, with no ownership check and no report of what was skipped.

## Right pattern - C#

```csharp
var editable = new List<ElementId>();
var skipped = new List<(ElementId Id, string Reason)>();

foreach (ElementId id in targetIds)
{
    if (doc.IsWorkshared)
    {
        CheckoutStatus status = WorksharingUtils.GetCheckoutStatus(doc, id, out string owner);
        if (status == CheckoutStatus.OwnedByOtherUser)
        {
            skipped.Add((id, "Owned by " + owner));
            continue;
        }

        ModelUpdatesStatus updates = WorksharingUtils.GetModelUpdatesStatus(doc, id);
        if (updates == ModelUpdatesStatus.UpdatedInCentral ||
            updates == ModelUpdatesStatus.DeletedInCentral)
        {
            skipped.Add((id, "Changed in central - Reload Latest first"));
            continue;
        }
    }
    editable.Add(id);
}

// Tell the user BEFORE writing when anything will be skipped:
// "312 doors can be updated. 9 are owned by other users and will be skipped. Continue?"
```

pyRevit:

```python
from pyrevit import revit, DB

doc = revit.doc
editable, skipped = [], []
for eid in target_ids:
    if doc.IsWorkshared:
        status = DB.WorksharingUtils.GetCheckoutStatus(doc, eid)
        if status == DB.CheckoutStatus.OwnedByOtherUser:
            info = DB.WorksharingUtils.GetWorksharingTooltipInfo(doc, eid)
            skipped.append((eid, "Owned by " + info.Owner))
            continue
        updates = DB.WorksharingUtils.GetModelUpdatesStatus(doc, eid)
        if updates in (DB.ModelUpdatesStatus.UpdatedInCentral, DB.ModelUpdatesStatus.DeletedInCentral):
            skipped.append((eid, "Changed in central - Reload Latest first"))
            continue
    editable.append(eid)
```

Rules that go with it:

- The check is a snapshot. Still handle a failed write for a single element and add it to the skipped list.
- A type parameter is owned through the type element, not the instance. Check the id you will actually write to.
- The result lists skipped elements with owner names, and offers to select them or export the list.
- Read-only tools need none of this.

## Verify (needs two Revit sessions or two users)

1. User A opens a local copy and edits one target door without syncing.
2. User B runs the tool on all doors.
3. Before writing, the tool says one door is owned by User A. After writing, the result lists that door as skipped and all others as changed.
