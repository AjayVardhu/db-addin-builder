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
// "312 doors can be updated. 9 are owned by other users and will be skipped."

// Then borrow them, in ONE call, before the transaction starts. Revit asks the central model,
// so this closes the gap between the check above and the write. Write only what came back.
if (doc.IsWorkshared && editable.Count > 0)
{
    ICollection<ElementId> borrowed = WorksharingUtils.CheckoutElements(doc, editable);
    var owned = new HashSet<ElementId>(borrowed);
    foreach (ElementId id in editable.Where(id => !owned.Contains(id)).ToList())
        skipped.Add((id, "Could not be borrowed - another user took it"));
    editable = editable.Where(owned.Contains).ToList();
}
```

pyRevit:

```python
from System.Collections.Generic import List
from pyrevit import revit, DB
import dbcompat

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

if doc.IsWorkshared and editable:
    # Borrow in ONE call before the transaction; write only the ids Revit returns.
    ids = List[DB.ElementId](editable)                 # from System.Collections.Generic import List
    owned = set(dbcompat.id_value(i) for i in DB.WorksharingUtils.CheckoutElements(doc, ids))
    skipped += [(eid, "Could not be borrowed - another user took it")
                for eid in editable if dbcompat.id_value(eid) not in owned]
    editable = [eid for eid in editable if dbcompat.id_value(eid) in owned]
```

Rules that go with it:

- `GetCheckoutStatus` reads a local copy that can be out of date ([Autodesk API reference](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/1a4b4bbb-060d-1f42-fbb2-ab85081f8e7f.htm)). `CheckoutElements` asks the central model and returns the ids the user now owns ([CheckoutElements](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/5553298f-e8a3-13f1-3f1b-f3505e82eb5c.htm)), so borrow before writing and write only those. Call it once for all elements, before `Start()`. It may borrow more than asked (a whole group), and it waits while another user holds the central model's lock: say "Borrowing elements from the central model..." first, and catch the `Central...` exceptions with a plain message ("The central model could not be reached. Nothing was changed.").
- Still handle a failed write for a single element and add it to the skipped list.
- A type parameter is owned through the type element, not the instance. Check the id you will actually write to.
- The result lists skipped elements with owner names, and offers to select them or export the list.
- Read-only tools need none of this.

## Verify (needs two Revit sessions or two users)

1. User A opens a local copy and edits one target door without syncing.
2. User B runs the tool on all doors.
3. Before writing, the tool says one door is owned by User A. After writing, the result lists that door as skipped and all others as changed.
