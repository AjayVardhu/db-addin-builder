# Common jobs: the route, the cards and the trap for each

**Status:** The choice of jobs and the advice are the author's judgment, from the cards they point to. API members named here: Compiles for Revit 2021 to 2027 (`compile-check/Cards.cs`, class `Recipes`), except PDF export which needs Revit 2022 or later. No recipe on this page has been run in Revit as written. Each card carries its own evidence.

Most requests for a Revit tool are one of a small number of jobs. Find the job below before designing anything: it gives the starter to begin from, the cards to read and the trap that is particular to that job. The examples say "doors", but the pattern is the same for every discipline: the category table at the end gives the names for architecture, structure and MEP.

## Start with a tool brief

The default is references/ask-first.md. Some users would rather answer everything in one go: offer them this brief. They fill in what they know and leave the rest; ask about the gaps afterwards as ask-first says.

```
1. What I do by hand today, and how often:
2. Which elements (doors, ducts, sheets, views...) and how I choose them
   (selected / the active view / the whole model):
3. What should change, or what I want listed (parameter name, from what to what):
4. About how many elements:
5. Revit year. pyRevit installed (which version, from pyRevit tab > About)? Can I install software?
6. Is the model workshared? Are linked models part of the job?
7. What must never happen (for example: never touch the structural model, never renumber issued sheets):
```

Do not ask for model files, client names or project names (references/beginner.md).

## The jobs

| The job | Start from | Cards | The trap in this job |
|---|---|---|---|
| **List what is wrong**: elements with an empty or wrong parameter, untagged, unplaced, duplicated | `--kind read` | 10, 11 | A count that disagrees with the schedule. Say what was counted and what was left out (card 11). |
| **Set one value on many elements** | `--kind job` (references/quick-build.md) | 2, 5, 11 | The parameter is a type parameter, so every element of that type changes. Show the count first (card 11). |
| **Renumber**: door marks, room numbers, sheets, grids | `--kind job` (references/quick-build.md) | 2, 4, 11 | Order. Ask how to order them (by level, then left to right; along a path; by room) and show the first five new numbers before writing. Duplicate numbers raise a warning for each element (card 4): write through temporary values or number in one pass. |
| **Copy one parameter into another** | `--kind job` (references/quick-build.md) | 2, 3, 5 | The two parameters store different kinds of value (text, number, length, an element). Convert through the parameter's own unit and formatting (card 3), and skip read-only targets with a reason. |
| **Fill parameters from Excel**, or export a list and bring it back | references/data-exchange.md | 2, 3, 5 | Matching rows to elements. Use `UniqueId`, never the row order or the Mark. Preview before writing; write only the cells that changed. |
| **Create sheets from a list** | `--kind job` (references/quick-build.md) | 2, 4 | A sheet number must be unique, and the title block is a type the user must choose from the model. Check every number against the existing sheets before the transaction, and report the ones that exist. |
| **Rename views or sheets in bulk** (prefix, find and replace, case) | `--kind job` (references/quick-build.md) | 2 | View names must be unique within their kind. Show old and new names side by side, mark the ones that would clash, and write none of the clashing ones. |
| **Place views on sheets** | `--kind write` | 2, 11, 16 | A view's size on paper is known only once it is placed: annotation and the label count, a view with its crop off covers everything it shows, and annotation keeps its paper size when the scale changes. Measure by placing in a rolled-back transaction (card 16). A view can be placed on one sheet only (legends and schedules are the exceptions); ask `Viewport.CanAddViewToSheet(doc, sheetId, viewId)` and report the views that are already placed. Schedules are `ScheduleSheetInstance`, not viewports. Measure from the title block, treat everything already on the sheet as an obstacle, keep scales set by a view template or a primary view, and leave sheets with issued revisions alone unless the user chose them. |
| **Batch export**: PDF, DWG, IFC, images | `--kind window` | 6, 14 | It is a long run with files as its result. Progress with Cancel (card 6); file names from the sheet number and name with characters Windows forbids removed; never overwrite without saying so; report where the files are. PDF export through the API exists from Revit 2022 (`PDFExportOptions`); earlier years print through a PDF printer. IFC export needs its own rolled-back transaction (card 14). |
| **Delete or purge**: unused views, empty sheets, unplaced rooms | `--kind window` | 2, 6, 11 | Deleting one element also deletes what depends on it. `doc.Delete(ids)` returns every id it removed: show that total, not the number the user ticked. The button says what it does ("Delete 12 sheets"), is not the default, and pinned elements are skipped (card 11). |
| **Model health report**: warnings, counts by category, file facts | `--kind read` | 10 | It must only read. `doc.GetWarnings()` gives the warnings Revit lists under Review Warnings; group them by text with counts. On a large model, filter every collector (card 10). |
| **Move, align or rotate elements** | `--kind write` | 2, 3, 9, 11 | Distances are typed in project units (card 3); pinned elements and group members are skipped (card 11); every pick comes before the transaction (card 9). |
| **A tool that stays open** while the user works (a palette, a live checker) | C# starter `ModelessCommand.cs` | 1 | Everything on card 1. Ask first whether a normal dialog that closes would do the job; it usually does, and it needs none of this. |

Whatever the job: scope question with counts when nothing is selected, one Undo step, skips reported with reasons, a result at the end (references/ux-patterns.md).

## When the job is not in the table

Describe it as: which elements, read or write, what input from the user, how many. Then pick the nearest row. If it reads only, start from `--kind read`; if it needs input, `--kind window`; if it is a table of values, data exchange. Check first that Revit does not already do it (references/plan-review.md step 2).

## The same patterns in every discipline

Use `BuiltInCategory`, never a category name (rule 11). Common ones:

| Discipline | Elements | BuiltInCategory |
|---|---|---|
| Architecture | Doors, windows, walls, floors, rooms | `OST_Doors`, `OST_Windows`, `OST_Walls`, `OST_Floors`, `OST_Rooms` |
| Structure | Framing (beams, braces), columns, foundations, rebar | `OST_StructuralFraming`, `OST_StructuralColumns`, `OST_StructuralFoundation`, `OST_Rebar` |
| Mechanical | Ducts, duct fittings, mechanical equipment, air terminals, spaces | `OST_DuctCurves`, `OST_DuctFitting`, `OST_MechanicalEquipment`, `OST_DuctTerminal`, `OST_MEPSpaces` |
| Plumbing and piping | Pipes, pipe fittings, plumbing fixtures | `OST_PipeCurves`, `OST_PipeFitting`, `OST_PlumbingFixtures` |
| Electrical | Cable trays, conduits, electrical equipment and fixtures, lighting fixtures | `OST_CableTray`, `OST_Conduit`, `OST_ElectricalEquipment`, `OST_ElectricalFixtures`, `OST_LightingFixtures` |
| Documentation | Sheets, views, grids, levels | `OST_Sheets`, `OST_Views`, `OST_Grids`, `OST_Levels` |

Discipline points to say before building:

- **MEP:** elements belong to systems and are connected. Changing a size or moving one element can resize or move its neighbours. Try on three connected elements first, and count what changed, not what was targeted.
- **Structure:** an analytical model may follow the physical elements, and rebar is hosted. After a write, check a host and what it hosts.
- **Rooms and spaces:** a room exists in one phase and can be unplaced or not enclosed. A tool that reads "the room of this door" must say which phase it used.

To find the internal name of a parameter or category for the user's own element, use RevitLookup (references/debugging.md) instead of guessing.

## Verify (5 minutes)

1. The answer names the row of the table it follows, or says why none fits.
2. The trap of that row is handled in the code and visible in the result message.
3. The first test is written: three elements on a disposable model, the expected result, and one Ctrl+Z.
