# Card 11 - Model traps: the elements a tool finds are not always the elements the user means

**Status:** From docs (Revit API reference 2026 and Autodesk's Revit help; each fact names its source below). The C# compiles for Revit 2021 to 2027. Nothing on this card has been run in Revit yet. The pyRevit code is not run in Revit either.

## Symptom

The tool runs with no error and the count looks wrong, or the model is wrong afterwards:

- "It says 240 doors. The schedule says 212."
- "It missed every door in the linked model."
- "It changed doors we demolished two phases ago."
- "It failed on the apartments" (they are groups), or it stopped with *Changes to groups are allowed only in group edit mode*.
- "I selected three doors and every door of that type changed."

## Why

A `FilteredElementCollector` returns what is stored in this model file, not what the user sees in a view or a schedule. A view applies a phase filter, a design option and visibility; a collector on the whole model applies none of them. Code written by an AI assistant usually treats "all doors" as one simple list.

## The traps

| Trap | What the tool gets | How to tell | What to do |
|---|---|---|---|
| **Linked models** | Nothing from a link. A collector on the open model does not search linked files. | Count `RevitLinkInstance` elements. Each link's own elements are in `link.GetLinkDocument()` (null when the link is not loaded). | Elements in a link cannot be changed from the host model. If the model has links, say so in the result: "3 linked models were not checked." Read from a link only when the user asks for it. |
| **Groups** | Group members come back like any element. Changing one outside group edit mode is refused by Revit when the group type has more than one instance; with a single instance Revit allows it and shows a warning. The API has no group edit mode. | `element.GroupId` is not `ElementId.InvalidElementId`. | Skip group members by default and report them: "In a group - edit the group type". Do not ungroup to get around it unless the user asks. |
| **Design options** | Elements of every option, primary and secondary, together with the main model. | `element.DesignOption` is not null; `DesignOption.IsPrimary`. | Leave out elements of secondary options unless the user chose that option. Say how many were left out. |
| **Phases** | Demolished and future elements with everything else. | `element.HasPhases()`, then `element.DemolishedPhaseId` and `element.CreatedPhaseId`. | Leave out demolished elements by default and say how many. Ask when the tool is about phases. |
| **Pinned elements** | They are returned. Moving one fails: `ElementTransformUtils.MoveElement` throws `InvalidOperationException`, and deleting raises a warning. | `element.Pinned` | A tool that moves, rotates or deletes skips pinned elements and reports them. Never unpin without asking. A tool that only writes a text or number parameter does not need this check. |
| **Nested families** | A family nested inside another and marked Shared appears as its own element, so it is counted beside its parent. | `familyInstance.SuperComponent` is not null. | Decide with the user whether nested parts count. Say which was done: "38 doors (4 nested panels not counted)". |
| **Type parameters** | A parameter can belong to the type, not the element. Writing it changes every element of that type, selected or not. | The instance has no such parameter; the type element (`doc.GetElement(element.GetTypeId())`) has it. | Before writing a type parameter, count the elements of that type in the model and show it: "This changes 3 types, used by 146 doors." |
| **Sheets with issued revisions** | Sheets returned with every other sheet. Renumbering, renaming or rearranging one changes a drawing that was already sent out, and the issued record no longer matches the model. | `sheet.GetAllRevisionIds()` holds a `Revision` whose `Issued` is true. | Leave these sheets out of any job that changes sheets or what is on them, name them in the result with the revision ("A-101: issued in revision 3"), and include them only when the user explicitly chooses to. Under ISO 19650 an issued sheet changes through a new revision, not in place. |

When the scope is the **active view**, the view has already applied its own phase filter, design option and visibility, because the collector is given the view id. Whole model is the scope where these traps bite. That is one more reason the scope question shows counts (references/ux-patterns.md).

## Wrong code AI usually writes

```csharp
// "All doors" - also demolished doors, doors in rejected design options and nested panels,
// and none from the linked architect's model. Group members will stop the transaction.
foreach (Element door in new FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_Doors)
                                                          .WhereElementIsNotElementType())
    door.get_Parameter(BuiltInParameter.ALL_MODEL_MARK).Set(next++.ToString());
```

## Right pattern - C#

One function gives the reason an element is left out, or null when it stays in. Put it beside the worksharing check, so every skip lands in the same report.

```csharp
/// <summary>Why this element is left out of a whole-model job, or null when it stays in.</summary>
public static string ModelReason(Element element, bool willMoveOrDelete)
{
    if (element.GroupId != ElementId.InvalidElementId)
        return "In a group - edit the group type";
    if (willMoveOrDelete && element.Pinned)
        return "Pinned";
    DesignOption option = element.DesignOption;
    if (option != null && !option.IsPrimary)
        return "In design option '" + option.Name + "' (not primary)";
    if (element.HasPhases() && element.DemolishedPhaseId != ElementId.InvalidElementId)
        return "Demolished";
    FamilyInstance instance = element as FamilyInstance;
    if (instance != null && instance.SuperComponent != null)
        return "Nested in another family";
    return null;
}

/// <summary>How many Revit links are placed in this model. Their elements were not searched.</summary>
public static int LinkCount(Document doc)
{
    return new FilteredElementCollector(doc).OfClass(typeof(RevitLinkInstance)).GetElementCount();
}

/// <summary>The issued revisions shown on this sheet, as "number description". A job that changes
/// sheets leaves a sheet with any of them out unless the user chose to include it.</summary>
public static IList<string> IssuedRevisions(Document doc, ViewSheet sheet)
{
    var issued = new List<string>();
    foreach (ElementId id in sheet.GetAllRevisionIds())
    {
        Revision revision = doc.GetElement(id) as Revision;
        if (revision != null && revision.Issued)
            issued.Add(revision.RevisionNumber + " " + revision.Description);
    }
    return issued;
}

/// <summary>How many elements in the model use this type. Show it before writing a type parameter.</summary>
public static int UsersOfType(Document doc, Element sample)
{
    ElementId typeId = sample.GetTypeId();
    int count = 0;
    foreach (Element other in new FilteredElementCollector(doc)
                 .OfCategoryId(sample.Category.Id).WhereElementIsNotElementType())
        if (other.GetTypeId() == typeId) count++;
    return count;
}
```

## Right pattern - pyRevit (IronPython 2.7)

```python
def model_reason(element, will_move_or_delete=False):
    """Why this element is left out of a whole-model job, or None when it stays in."""
    if element.GroupId != DB.ElementId.InvalidElementId:
        return "In a group - edit the group type"
    if will_move_or_delete and element.Pinned:
        return "Pinned"
    option = element.DesignOption
    if option is not None and not option.IsPrimary:
        return "In design option '{}' (not primary)".format(option.Name)
    if element.HasPhases() and element.DemolishedPhaseId != DB.ElementId.InvalidElementId:
        return "Demolished"
    if isinstance(element, DB.FamilyInstance) and element.SuperComponent is not None:
        return "Nested in another family"
    return None



def issued_revisions(sheet):
    """The issued revisions shown on this sheet. Leave the sheet out unless the user chose it."""
    found = []
    for rev_id in sheet.GetAllRevisionIds():
        revision = doc.GetElement(rev_id)
        if revision is not None and revision.Issued:
            found.append("{} {}".format(revision.RevisionNumber, revision.Description))
    return found

link_count = DB.FilteredElementCollector(doc).OfClass(DB.RevitLinkInstance).GetElementCount()
```

Use it where the starters build their skip list (`split_editable` in `write_script.py`, the loop in `WriteCommand.cs`): add the model reason before the worksharing reason. The starters do not include it yet, because it has not been run in Revit.

## Rules

- For a whole-model scope, apply the checks above and report every element left out, with its reason, in the same result as the other skips. Never leave elements out silently.
- If the model has links, say that linked models were not searched.
- If a count will be compared with a schedule, say what the tool counted and what it left out; a schedule has its own phase, filter and "Include elements in links" setting, so the two can differ for good reasons.
- Before writing a type parameter, show how many elements use those types.
- A job that renumbers, renames or rearranges sheets leaves sheets with issued revisions out by default and lists them in the result. Changing one needs an explicit choice in the dialog ("Include 4 issued sheets"), off by default, and the result names each issued sheet that was changed.
- Do not ungroup, unpin, or change a design option or phase to make a write succeed, unless that is the job the user asked for.
- These are defaults. When the user's job is about demolished elements, a design option or groups, do what the job needs and say so.

## Sources

- Links: Revit API Developer's Guide, "Revit Links" (`RevitLinkInstance.GetLinkDocument()`); API reference, `FilteredElementCollector(Document, ElementId, ElementId)` for a link's visible elements in a host view.
- Groups: API reference, `BuiltInFailures.GroupFailures` - `AtomViolationWhenMultiPlacedInstances` ("Changes to groups are allowed only in group edit mode...") and `AtomViolationWhenOnePlaceInstance` ("...The change is being allowed because there is only one instance of the type."). That the API has no group edit mode: The Building Coder, "Editing Elements inside Groups", and the open Revit Ideas request "Group Edit mode in API".
- Design options: API reference, `ElementDesignOptionFilter` ("an invalid id will filter elements not associated to a design option") and `PrimaryDesignOptionMemberFilter`.
- Phases: API reference, `Element.CreatedPhaseId`, `Element.DemolishedPhaseId`, `Element.HasPhases`, `ElementPhaseStatusFilter`; Revit help, "Phase Properties for Elements".
- Pinned: API reference, `Element.Pinned` ("may not be moved, and warnings will be issued when an attempt is made to delete it") and `ElementTransformUtils.MoveElement` (throws `InvalidOperationException` "if it is pinned").
- Issued sheets: API reference, `ViewSheet.GetAllRevisionIds` ("the ordered array of Revisions which participate in the sheet's revision schedules") and `Revision.Issued` ("Indicates whether this Revision has been issued"), 2021 and 2024. That an issued deliverable is changed through a new revision: ISO 19650-2, information container status and revision.
- Nested families: The Building Coder, "Nested Family Instance" (shared nested families are exposed at project level; `SuperComponent`).
- Not sourced, the author's understanding, check before relying on it: that a parameter write on a pinned element is allowed; that instance parameters set to "values can vary by group instance" can be written on group members.

## Verify (10 minutes, on a disposable model)

1. Make a model group of two doors and place it twice. Demolish one other door. Put one door in a secondary design option. Pin one door.
2. Run the tool on the whole model. The result lists the four group doors as "In a group", the demolished door as "Demolished" and the option door by its option name. Nothing stops with a group error.
3. Run a tool that moves elements: the pinned door is listed as "Pinned" and stays where it was.
4. Link another model that contains doors and run again: the result says the linked model was not searched, and the count is unchanged.
5. Issue a revision that is shown on one sheet. Run a sheet renumbering tool on all sheets: that sheet is listed as "issued in revision 1" and keeps its number. Tick the include option and run again: it is renumbered and named in the result.
6. Compare the tool's count with a door schedule of the same phase and explain every difference from the skip list.
