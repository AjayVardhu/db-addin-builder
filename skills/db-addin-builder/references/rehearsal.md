# Rehearsal: run the whole tool before Revit does

**Status:** The stand-in follows the real API of each year for names, arguments and properties. What the members do is written by hand from Autodesk's documentation, pyRevit's source and these cards. It is not Revit: the check in Revit still comes last. `revit-tests/compare_script.py` in the repository tests these assumptions in a real Revit.

`python scripts/db_rehearse.py <script.py or .pushbutton folder>`

## The situations

| Situation | What it answers |
|---|---|
| Normal model | Does it run to the end, what does it change, how many Undo entries |
| With a selection (3 doors, 1 wall) | Does it respect the selection |
| Shared with colleagues | Does it leave alone what Ana owns or has changed in central |
| Revit refuses the change | Does it still say "12 doors numbered" when Revit kept none |
| An error halfway | Is the model half changed, or everything undone |
| The user backs out of dialog 1, 2, 3 ... | Does Cancel or Esc really stop it |
| Empty model | Does it stop with a clear sentence |
| Run twice | Does the second run change things again |

The model has 12 doors (empty, duplicate and "None" Marks; one each in a group, in a secondary option, demolished, nested, pinned), 4 walls, 2 windows, 4 rooms (one not placed, two with the same number), 9 views with a template, a dependent view and `{3D}`, and 4 sheets (one issued, one placeholder).

## What a finding means

| Finding | Fix |
|---|---|
| Revit kept nothing, and the tool still says ... | Check that `Commit()` returned `Committed` before the result (references/transactions.md) |
| It writes to elements a colleague owns or has changed | Check and borrow first, skip with a reason (references/worksharing.md) |
| The user backed out, and the tool wrote 'None1' into the model, or changed it all the same | Test the answer of the dialog for `None` or `False` before the transaction (references/picking.md) |
| One click makes several entries in the Undo list | One transaction, or a group with `Assimilate()` (references/transactions.md) |
| It changes an element that is in a group, demolished, nested ... | Skip it with a reason, or say in the result that this is wanted (references/model-traps.md) |
| After the error the model stays half changed | One transaction around the loop, rolled back on an error |
| The script stops with an error | The line is named. If the error is one Revit would not give, the stand-in is wrong: say so and check in Revit |
| `Set(...)` on a parameter that stores another type | Give text for a text, `float(...)` for a length, an ElementId for an element, and look at what `Set` returns |
| Not rehearsed from line N | The stand-in lacks that member. Everything before it was rehearsed; read the rest yourself |

## Limits

- pyRevit scripts only. It knows parameters, names, types, views, sheets, viewports, selection, deleting and moving best. Tags, dimensions, colour overrides, changing the type of a wall, `SetValueString`, revisions, filters, schedules, floors, geometry, families and exports end in "not rehearsed".
- It runs on Python 3 and translates the usual Python 2 forms. What it cannot translate ends in "not rehearsed", with the line.
- A window that stays open is played too: its clicks come outside Revit's turn, so a transaction started there fails as in Revit, and an `ExternalEvent` runs after the click. One click on the main button, then the window is closed.
- Windows from XAML: names, texts, ticks, lists and handlers work; the drawing does not. The main button needs `IsDefault="True"`.
- A small model says nothing about speed.
- It runs the script on this computer. It stops the script when it starts a program, uses the network or changes a file outside a temporary folder, but it is not a sandbox: do not rehearse code from strangers.
