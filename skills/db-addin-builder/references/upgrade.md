# Upgrade an existing tool

**Status:** The process is the author's design. Dynamo facts: From docs (Dynamo blog, Dynamo Primer host map, Revit 2027 What's New) and the Dynamo for Revit source. `scripts/db_dyn.py` was checked against graphs saved by Dynamo 2.7 and 4.1 from the Dynamo repository. No upgrade has been run in Revit by this project yet.

Use this when someone has a tool that works and wants it somewhere else:

- a Dynamo graph that should become a pyRevit button or a C# command
- a script or add-in that must run in a newer Revit year
- a tool written earlier, by a person or an AI, that should be brought up to the rule cards

## Rule zero - same behavior first

An upgrade changes where the tool runs, not what it does. So:

1. **Before touching anything, record what the tool does now.** On a copy of a real model: what was selected or typed, how many elements changed, three or four values before and after, what it reported. Save this as the "before" result.
2. Move the tool.
3. Run the new version on the same copy with the same input. The result must match the "before" result.

Improvements are a separate list the user agrees to. Two exceptions are made without asking, and said in one line each: a fault that review.md ranks Critical is fixed, and the result report (always-on rule 6) is added if missing.

## Step 1 - take an inventory, do not read and guess

| The tool is | Run | Without code execution |
|---|---|---|
| A Dynamo graph (`.dyn`) | `python scripts/db_dyn.py graph.dyn` | Ask the user to open the `.dyn` in Notepad and paste it (it is text), or to paste each Python node's code and list the other nodes. |
| A pyRevit script or extension, C# project, macro | `python scripts/db_check.py <folder>` | Read the code against references/safety-check.md. |

`db_dyn.py` lists the Dynamo version that saved the graph, the run mode, what the user fills in, every Python node with its engine and safety check result, the Revit nodes, and the packages the graph cannot run without. Read every Python node in full before writing anything: `--code` prints them.

Then ask only what the inventory cannot show: which Revit years it must run in, who runs it, and what result they expect.

## Step 2 - choose where it goes

| Situation | Target |
|---|---|
| The user cannot install software | Stay in Dynamo. Update the Python engine and the cards only: references/no-install.md. |
| An architect or coordinator, a team that has pyRevit | A pyRevit button. Start from `scripts/db_new_pyrevit.py`, then move the logic in. |
| A product, many machines, or a need pyRevit cannot meet | A C# add-in: references/versions.md, references/architecture.md. |
| A newer Revit year only | Same kind of tool. Go to "Old tool, newer Revit year" below. |

Do not edit a copy of the graph's Python into shape. Start from the starter, which already follows the cards, and bring the logic across one step at a time.

## Dynamo graph to pyRevit - what each part becomes

| In the graph | In a pyRevit button |
|---|---|
| `DocumentManager.Instance.CurrentDBDocument` | `revit.doc` (`from pyrevit import revit, DB`) |
| `IN[0]`, input nodes, Dynamo Player fields | The current selection first; then `pyrevit.forms` pick lists for categories, levels, parameters; fixed settings as named values at the top of the script |
| Select Model Element(s) nodes | `revit.get_selection()`, or a pick with Esc handled (references/picking.md) |
| Categories + All Elements of Category | A `FilteredElementCollector` with `OfCategory` (references/speed.md) |
| `UnwrapElement(x)` | Nothing. pyRevit already hands over Revit API elements. |
| Dynamo element members: `.GetParameterValueByName`, `.SetParameterByName`, `.Name` on a wrapped element | Revit API parameters: `get_Parameter(BuiltInParameter...)`, `.AsString()`, `.Set(...)` (always-on rule 11) |
| `TransactionManager.Instance.EnsureInTransaction(doc)` ... `TransactionTaskDone()` | One `DB.Transaction` you open and commit yourself, with the commit result checked (references/transactions.md) |
| **Numbers from Dynamo nodes and Dynamo geometry** | **Convert.** See the next section. |
| `.ToXyz()`, `.ToPoint()`, `.ToDSType()`, `.ToRevitType()`, `Point.ByCoordinates`, other Dynamo geometry | Do not exist outside Dynamo. Use Revit API geometry: `DB.XYZ`, `DB.Line.CreateBound`, in internal feet. |
| A node that runs once per list item by itself (Dynamo calls this lacing or replication) | An explicit `for` loop |
| Custom nodes and package nodes (Clockwork, Rhythm, archi-lab and others) | Do not exist outside Dynamo. Each is rewritten with Revit API calls or dropped. List them for the user and ask what each does if unclear. |
| Excel nodes | references/data-exchange.md |
| `OUT` and Watch nodes | The result report in the output window: counts, then the skipped list with reasons (references/pyrevit.md) |
| Python 3 code in a CPython3 or PythonNet3 node | IronPython 2.7 by default: no f-strings, type hints or `pathlib` (references/pyrevit.md). The safety check finds them. |
| Run mode Automatic | Nothing. A button runs once per click. |

## The unit trap in every port

Dynamo's Revit nodes and geometry work in the **project's display units**. The Dynamo for Revit source shows it: its parameter nodes convert values to display units on the way out and back on the way in, and `Point.ToXyz()` converts to feet unless told not to. The Revit API always works in **internal feet**.

So a graph that read a wall height as `3000` from a parameter node gets `9.84` from `param.AsDouble()` in the port. A number the user typed into a Dynamo slider as millimetres must be converted before it reaches an API call. Raw API calls inside the graph's own Python nodes were already in feet and stay as they are.

For every number in the graph, write down which side it came from, then convert at the point of input and output with the document's own units (references/units.md). This is the first thing to compare in the "before" and "after" results.

## Old tool, newer Revit year

1. Name the two years: the newest one it works in, and the one it must reach.
2. Read the rows between them in references/version-matrix.md. Each row is a possible break. For Revit 2025, 2026 and 2027, references/migration.md has the full table for each year and the work list.
3. Run the safety check. `removed-units-api` and `element-id-int` are the two it finds most often in old tools.
4. By kind of tool:

| Tool | What changes between years |
|---|---|
| pyRevit script | Update pyRevit itself first; an old pyRevit may not load in the new Revit. The script stays one file for all years: put year differences in `lib/dbcompat.py`, never in the buttons (references/version-matrix.md). |
| C# add-in | Crossing 2024 to 2025 changes the runtime from .NET Framework 4.8 to .NET 8, and 2027 needs .NET 10: a new project style, one build per year, and every library must exist for the new runtime (references/versions.md, references/architecture.md A7). Build with warnings shown: each "obsolete" warning is next year's break. |
| Dynamo graph | The Python engine. From Dynamo 2.13 (Revit 2023) the IronPython2 engine is no longer part of Dynamo itself; it is a separate package (DynamoIronPython2.7), so check it is installed on every machine. Dynamo 4 (Revit 2027) makes PythonNet3 the default and converts CPython3 nodes when the graph is opened, keeping a backup. Packages must also exist for the new Dynamo. Always open a copy of the graph in the new year. |
| Revit macro | From Revit 2025 the macro editor needs extra software installed, and document-level macros are gone (references/no-install.md). Move it to pyRevit, Dynamo or an add-in. |

5. Errors on the first run in the new year: decode them (`scripts/db_decode.py`, references/errors.md) before changing code.
6. Keep one codebase. A fix for the new year goes into the compatibility helper so the old years keep working; do not fork the tool per year.

## Bringing an old tool up to the cards

Review it first (references/review.md) and show the findings. Fix Critical and High findings; list the rest and let the user choose. Keep the author's names and structure. A small one-button script that works is not restructured (references/architecture.md step 1).

## Finish honestly

Say what was compared: the "before" and "after" runs, on which model and Revit year. A port that was only read or only compiled is a draft. State which Revit years the new tool has run in, and give the user the comparison steps for the years it has not.

## Verify (10 minutes)

1. Open the copy of the model used for the "before" result. Run the new tool with the same selection and input.
2. Counts match. The three or four recorded values match, to the last digit shown in Properties.
3. One Ctrl+Z undoes the run. The old tool and the new tool report the same skipped elements.
4. In the newer Revit year: the tool loads with no error on Revit start, and steps 1 to 3 pass there too.
