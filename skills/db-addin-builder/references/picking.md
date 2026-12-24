# Card 9 - Picking in Revit: Esc is an answer, not an error

**Status:** From docs (Revit 2026 API reference; pyRevit 6.5.4, 7.1.0 and 7.2.0 source). Not run in Revit yet. C#: Compiles 2021-2027. The two C# type facts were checked with the C# compiler outside Revit (TESTING.md).

## Symptom

The tool says "Pick a wall". The user changes their mind and presses Esc. An error window appears with `OperationCanceledException` and a stack trace, as if something broke. In C#, Revit shows its own error dialog for the command.

## Why

Every pick method tells the tool about Esc by throwing an exception. Autodesk's API reference says so on `PickObject`, `PickObjects`, `PickPoint` and `PickElementsByRectangle`: cancelling, for example with Esc, throws an `OperationCanceledException`. Treat every `Pick...` method the same way. Code that does not expect it turns the most ordinary action in Revit into a crash report.

## Wrong code AI usually writes

```csharp
// 1. No handling at all: Esc ends in an error dialog.
Reference picked = uidoc.Selection.PickObject(ObjectType.Element, "Pick a wall");

// 2. Looks handled, is not. With only "using System;" this catches System.OperationCanceledException,
//    an unrelated .NET class. Revit throws Autodesk.Revit.Exceptions.OperationCanceledException.
try { picked = uidoc.Selection.PickObject(ObjectType.Element, "Pick a wall"); }
catch (OperationCanceledException) { return Result.Cancelled; }

// 3. Checking the result for null after example 1. Esc never returns null; it throws before this line runs.
if (picked == null) return Result.Cancelled;
```

With both `using System;` and `using Autodesk.Revit.Exceptions;` in the file, example 2 does not compile: error CS0104, ambiguous reference. Do not fix that by deleting the Revit `using`; that produces the silent version above.

## Right pattern - C#

```csharp
Reference picked;
try
{
    picked = uidoc.Selection.PickObject(
        Autodesk.Revit.UI.Selection.ObjectType.Element,
        new WallPickFilter(),                       // only walls highlight and can be clicked
        "Pick a wall (Esc to cancel)");             // shown in Revit's status bar
}
catch (Autodesk.Revit.Exceptions.OperationCanceledException)
{
    return Result.Cancelled;                        // Esc: stop quietly, nothing to report
}

Element wall = doc.GetElement(picked);
// ... now validate, then open the transaction ...
```

```csharp
public class WallPickFilter : Autodesk.Revit.UI.Selection.ISelectionFilter
{
    public bool AllowElement(Element element) { return element is Wall; }
    public bool AllowReference(Reference reference, XYZ position) { return false; }
}
```

## Right pattern - pyRevit

pyRevit's `revit.pick_element`, `revit.pick_elements`, their `_by_category` versions and `revit.pick_point` catch the exception and return `None` on Esc (checked in the pyRevit 6.5.4 and 7.1.0 source, `pyrevit/revit/selection.py`). `revit.pick_rectangle` returns `None` on Esc from 7.2.0; before that it lets the exception through, so treat it like a direct API call. Use the helpers first:

```python
from pyrevit import revit, script

wall = revit.pick_element("Pick a wall (Esc to cancel)")
if wall is None:            # Esc
    script.exit()
```

`revit.pick_elements(...)` returns `None` both on Esc and when the user clicks Finish with nothing picked. `revit.pick_element_by_category(category, message)` limits what can be clicked.

When calling the Revit API directly, catch Revit's exception by name:

```python
from pyrevit import revit, UI, script
from Autodesk.Revit.Exceptions import OperationCanceledException

uidoc = revit.uidoc
try:
    picked = uidoc.Selection.PickObject(UI.Selection.ObjectType.Element, "Pick a wall (Esc to cancel)")
except OperationCanceledException:
    script.exit()           # Esc: stop quietly
wall = revit.doc.GetElement(picked)
```

Do not use a bare `except:` or `except Exception:` around a pick. It hides Esc and every real fault the same way.

Rules that go with it:

- **Pick first, write later.** Finish every pick before `Start()`. Then Esc needs no roll back, and nothing is left in the Undo list.
- In C#, return `Result.Cancelled` only when nothing should be kept. Autodesk documents that when a command's result is not `Succeeded`, Revit undoes the changes the command made. A command that commits a change and then returns `Cancelled` loses that change.
- Use the current selection when there is one (always-on rule 5). Ask for a pick only when nothing suitable is selected.
- Always pass the status text, and say what to pick and how to leave: "Pick a wall (Esc to cancel)". For a pick-many loop: "Pick doors one by one (Esc to finish)". During a pick the user can zoom and pan but cannot use the rest of Revit, so the status bar is the only place for the instruction.
- Limit what can be picked with an `ISelectionFilter` (or pyRevit's category helper) instead of checking afterwards and showing "that was not a wall".
- `PickObjects` shows Finish and Cancel on Revit's options bar. Finish with nothing picked returns an empty list: treat it like Esc.
- In a pick-until-Esc loop, Esc ends the loop and the tool then works with what was picked. Say how many were picked before writing.
- A pick is a Revit API call. From a modeless window it must go through an external event, like any other: references/threading.md.
- The safety check looks at the whole file: one handled pick anywhere silences `pick-no-cancel` for the others in that file. Check each pick yourself.
- Other prompts that wait for the user in Revit can be cancelled the same way. Check the documentation of the method for `OperationCanceledException` before calling it.

## Verify (2 minutes)

1. Run the tool. At the pick prompt press Esc. No error window, no dialog, no new entry in the Undo list.
2. Run it again and pick an element of the wrong category: it does not highlight and cannot be clicked.
3. Run it again and pick a valid element: the tool continues, and the status bar showed the instruction while it waited.
