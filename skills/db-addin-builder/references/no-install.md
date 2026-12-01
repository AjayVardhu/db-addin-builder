# When nothing can be installed: Dynamo Python and Revit macros

**Status:** From docs. Not yet run in Revit or Dynamo by this project. Dynamo's Python engine differs by Revit year; confirm on the user's machine.

Many office users cannot install pyRevit, Visual Studio or the .NET SDK. Two routes need nothing beyond Revit itself. Ask "Can you install software on your computer?" before choosing a route. If the answer is no:

| Route | Works in | Best for |
|---|---|---|
| Dynamo with a Python Script node | Every supported Revit year. Dynamo ships with Revit (Manage tab > Dynamo). | Almost everyone. Default choice. |
| Revit macro in C# | Revit 2024 and older. The macro editor is built in. | People comfortable with a little C#, when Dynamo is disabled. |

From Revit 2025 the Macro Manager needs the .NET SDK and Visual Studio Code installed, so macros are no longer a no-install route there, and document-level macros are gone.

If neither is available (Dynamo and macros both disabled by policy), say so plainly: the user needs IT to allow one of them. Do not suggest workarounds around company policy.

## Route A - Dynamo Python Script node

### The whole-node skeleton

```python
import clr
clr.AddReference("RevitAPI")
clr.AddReference("RevitAPIUI")
clr.AddReference("RevitServices")
from Autodesk.Revit.DB import *
from RevitServices.Persistence import DocumentManager
from RevitServices.Transactions import TransactionManager

doc = DocumentManager.Instance.CurrentDBDocument
uidoc = DocumentManager.Instance.CurrentUIApplication.ActiveUIDocument

elements = UnwrapElement(IN[0])          # elements from a Dynamo selection node
if not isinstance(elements, list):
    elements = [elements]

changed, skipped = [], []

TransactionManager.Instance.EnsureInTransaction(doc)
try:
    for el in elements:
        # ... check, then write ...
        changed.append(el.Id)
finally:
    TransactionManager.Instance.TransactionTaskDone()

OUT = ["Changed: {}".format(len(changed)),
       "Skipped: {}".format(len(skipped)),
       skipped]
```

### How each rule card changes in Dynamo

| Card | In a Dynamo Python node |
|---|---|
| 1 Threading | Not applicable. Do not open windows from the node. Inputs come from Dynamo nodes. |
| 2 Transactions | Use `TransactionManager` as above; do not open your own `Transaction` inside it. One Run is the undo step. **Set the run mode to Manual** (bottom-left of Dynamo). In Automatic mode the graph re-runs on every change and writes again. |
| 3 Units | Unchanged and essential. API values inside the node are internal feet. Convert with `UnitUtils` at the point of input and output. Do not mix raw numbers from Dynamo number nodes into API calls. |
| 4 Failures | A failures preprocessor is unreliable to implement from Dynamo's default Python engine. Prevent warnings instead: check for duplicates or invalid values before writing and report them. Say this limit to the user. |
| 5 Worksharing | Unchanged. Check `WorksharingUtils.GetCheckoutStatus` and report skipped elements in `OUT`. |
| 6 Progress | No progress bar or Cancel is available. Tell the user Revit will look frozen during a long run. Run on a small selection first, then the full set. |
| 7 Versions | One script for all years. Read an id number with `el.Id.Value if hasattr(el.Id, "Value") else el.Id.IntegerValue`. |
| 8 Engine | Open the Python node editor and read the engine name shown there. Recent Revit years default to a CPython 3 engine; older graphs may use IronPython 2. Write for the engine shown and say which one you assumed. |
| 9 Picking | Prefer Dynamo's Select Model Element nodes for input. A pick called inside the Python node needs the same Esc handling as anywhere else: references/picking.md. |
| 10 Speed | Unchanged. Filter collectors by category or class; no search or `Regenerate` inside a loop. |

More Dynamo specifics:

- `UnwrapElement(...)` is required to turn Dynamo elements into Revit API elements.
- Revit API methods that take a collection of ids need a .NET list: `from System.Collections.Generic import List` then `List[ElementId](ids)`.
- There is no `pyrevit` here. Never import it.
- The result is whatever is assigned to `OUT`. Return counts first, then the skipped list with reasons. Connect a Watch node to read it.
- To use the current Revit selection without a selection node: `uidoc.Selection.GetElementIds()`.

### Steps to give a beginner

1. Revit: Manage tab > Dynamo. Choose New.
2. Bottom-left: change Automatic to **Manual**.
3. Right-click the empty canvas, type "Python Script", click it. A node appears.
4. Add a "Select Model Elements" node, click Select, pick elements in Revit, and wire it to the Python node's IN[0].
5. Double-click the Python node. Delete what is there, paste the whole script, click Save Changes.
6. Add a "Watch" node and wire the Python node's OUT to it.
7. Click Run. Read the Watch node.
8. Save the graph as a `.dyn` file.

The same safety rules apply: a copy of the model first, save before running, check a few elements by eye, one Ctrl+Z should undo the run.

### Sharing with colleagues

Send the `.dyn` file. Colleagues run it from Manage > Dynamo Player without opening the graph. Right-click each input node and tick "Is Input" so Dynamo Player shows it as a field. Keep the graph to core Dynamo nodes plus the Python node, so nobody needs extra packages.

## Route B - Revit macro (Revit 2024 and older)

1. Manage tab > Macro Manager > Application tab > Module > name it, language C#.
2. Select the module > Macro > name it. The built-in editor opens.
3. Paste the method inside the `ThisApplication` class, build (F8), close the editor.
4. Run it from Macro Manager.

```csharp
public void RenumberDoors()
{
    UIDocument uidoc = this.ActiveUIDocument;
    Document doc = uidoc.Document;

    bool kept;
    using (Transaction t = new Transaction(doc, "Renumber doors"))
    {
        t.Start();
        // ... writes ...
        kept = t.Commit() == TransactionStatus.Committed;
    }
    TaskDialog.Show("Renumber doors", kept ? "Changed: 0. Skipped: 0." : "Nothing was changed. Revit did not keep the change.");
}
```

- Every C# rule card applies unchanged.
- The built-in editor uses an older C# compiler. Write plain C#: no newest-syntax features. If a build error points at syntax, simplify that line.
- If Macro Manager is greyed out or macros will not run, macros are disabled in Revit's options or by IT. Do not work around it.
- Macros stay on one machine and one Revit year. For sharing, Dynamo is easier.
- Tell the user this route ends at Revit 2025, so a tool they want to keep should move to Dynamo, pyRevit or an add-in later.
