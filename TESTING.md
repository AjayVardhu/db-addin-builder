# Evidence log

The skill targets Revit 2021 to 2027. Each card earns evidence per year at three levels. Never round a level up.

| Level | How it is earned | Who |
|---|---|---|
| From docs | Written from Autodesk / pyRevit documentation | Starting point for every cell |
| Compiles | The GitHub "compile" check is green for that year (C# only) | Automatic, on every push |
| Ran in Revit | The card's Verify step was run in that year on a disposable model | Author (2024) and named contributors (other years) |

## 1. Compiles (C#) - filled by CI

Result of the GitHub run on 27 Nov 2026 (commit b113f83): every year built with 0 warnings and 0 errors. This covers the C# in `compile-check/Cards.cs` (cards 1 to 7). It does not cover the pyRevit or Dynamo code, or the project file template in the versions card.

| | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 | 2027 |
|---|---|---|---|---|---|---|---|
| compile-check/Cards.cs | PASS | PASS | PASS | PASS | PASS | PASS | PASS |

A red year is useful: it shows exactly which member is missing there. Fix the card, not the check.

## 2. Ran in Revit

Write PASS or FAIL with date, Revit build and who ran it. Blank means not run.

| Card | Language | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 | 2027 |
|---|---|---|---|---|---|---|---|---|
| 1 Threading | C# | | | | | | | |
| 1 Threading | pyRevit | | | | | | | |
| 2 Transactions | C# | | | | | | | |
| 2 Transactions | pyRevit | | | | PASS 28 Nov 2026, 2024.3, Ajay | | | |
| 3 Units | C# | | | | | | | |
| 3 Units | pyRevit | | | | PASS 28 Nov 2026, 2024.3, Ajay | | | |
| 4 Failures | C# | | | | | | | |
| 4 Failures | pyRevit | | | | | | | |
| 5 Worksharing | C# | | | | | | | |
| 5 Worksharing | pyRevit | | | | | | | |
| 6 Progress | C# | | | | | | | |
| 6 Progress | pyRevit | | | | | | | |
| 7 Versions: build and load | C# | | | | | | | |
| 8 Engine and forms | pyRevit | | | | PASS 28 Nov 2026, 2024.3, Ajay (partial, see log) | | | |
| UX: dark-theme icon | C# | n/a | n/a | n/a | | | | |
| UX: dark-theme icon | pyRevit | n/a | n/a | n/a | | | | |

For pyRevit rows also note the pyRevit version and engine.

## 3. Run log (Revit 2024)

Each entry: date, who, Revit build, pyRevit version and engine, button and the commit it was built from, steps and result.

### 28 Nov 2026 - Doors Without Mark (read starter) - PASS

- Ran by: Ajay. Revit 2024.3 (24.3.40.26, 20250918_1515). pyRevit 6.5.4.26228+1146, IronPython 2.7.12, Rocket mode on.
- Button: `read_script.py` generated with `db_new_pyrevit.py` from branch `review-before-revit-tests` (read starter unchanged from `benchmark-first-run`).
- Model: disposable, one wall, 3 doors, Mark cleared on one.
- Whole model, nothing selected: "Checked: 3 (whole model) | Empty 'Mark': 1", one row with a working id link. PASS.
- "Select them in Revit?" Yes: exactly that door selected. PASS.
- Two marked doors selected: "Checked: 2 (selection) | Empty 'Mark': 0", "Nothing to fix." PASS.
- Undo list after the runs: no entry from the tool (read-only opens no transaction). PASS.
- What this proves for card 8: the IronPython 2.7 script runs, and `forms.alert` (yes/no), `output.print_md`, `output.print_table`, `output.linkify`, `revit.get_selection()` and `.set_to()` work in this pyRevit version. Other `forms` members in card 8's table remain From docs.
- Not covered: `lib/dbcompat.py` (the read starter does not import it). Dark-theme icon: the dark icon showed in the dark theme; the light theme was not checked, so the icon row stays blank.

### 28 Nov 2026 - Set Comments (write starter, card 2) - PASS

- Ran by: Ajay. Same Revit build and pyRevit as above.
- Button: `write_script.py` from branch `review-before-revit-tests` (own `DB.Transaction`, commit status checked).
- Model: same wall, 13 doors made with Copy (Multiple), not Array, so no groups.
- 13 doors selected, Yes: "Changed: 13 | Skipped: 0 | Scope: selection", "One Ctrl+Z undoes this whole change." PASS.
- Properties with all 13 selected: Comments = CHECKED (not `<varies>`). PASS.
- Undo list: exactly one new entry, "Set Comments on elements". PASS.
- One Ctrl+Z: Comments empty on all 13. PASS.
- Redo, run again on the same 13: "Nothing to change. 13 element(s) checked; the reasons are in the output window." PASS. Output window: "Nothing was changed" and a table of all 13 doors, each "Already 'CHECKED'", with working id links.
- Not covered: the "Nothing was changed" path when Revit refuses the commit; worksharing skips (model not workshared); the no-selection "active view" prompt.

### 28 Nov 2026 - Move Up (card 3, units) - PASS, metric and imperial

- Ran by: Ajay. Same Revit build and pyRevit as above.
- Button: `revit-tests/move_up_script.py` with `lib/dbcompat.py`, branch `review-before-revit-tests`.
- Model: one floor on Level 1, Height Offset From Level 0. Project length unit: millimetres.
- Prompt showed "Move 1 element(s) up by (Millimeters):", built from the project unit with `LabelUtils.GetLabelForUnit`. PASS.
- Typed `1000`: "Moved up 1000: 1 | Skipped: 0", internal value 3.280840 ft, Height Offset 1000.0. PASS.
- One Ctrl+Z: Height Offset 0.0. PASS.
- Typed `1.5m`: read as 1500, internal value 4.921260 ft, Height Offset 1500.0. PASS.
- Typed `abc`: "'abc' is not a length. Enter a length, for example 1000." Nothing moved. PASS.
- Settles an open question: `clr.Reference[Double]` with `UnitFormatUtils.TryParse` works in pyRevit 6.5.4 / IronPython 2.7.12 (`dbcompat.parse_length`).
- Imperial run, same floor, Project Units > Length set to Feet and fractional inches:
  - Prompt showed "(Feet and fractional inches)" with no code change. PASS.
  - Typed `3' 0"`: Height Offset 3' 0", internal value 3.000000 ft. PASS.
  - Typed `900mm`: internal value 2.952756 ft (exactly 900 mm). PASS.
  - Finding: the output's `format_length` (`UnitFormatUtils.Format(..., False)`) applies the project's rounding. It showed `2' - 11 1/2"` while Properties showed the actual `2' 11 111/256"`. The move was exact; the reported figure was rounded. Card 3 now says so. It also writes `3' - 0"` where Properties writes `3' 0"`.


### 28 Nov 2026 (later) - starters changed after their Revit runs

After the runs above, `read_script.py` and `write_script.py` were changed to find Mark and Comments by `BuiltInParameter` through `dbcompat.find_param` (Revit translates built-in parameter names, so name lookup fails in other languages). The logic tested above is otherwise unchanged, but the changed files have not run in Revit. Re-run Doors Without Mark and Set Comments before relying on the PASS entries for the current starters.

## Author's plan with Revit 2024 only

1. Fill the whole 2024 column. Suggested order: cards 2, 3, 8, 1, 4, 6, 7, then 5 (needs two sessions on a workshared model).
2. Push to GitHub and read the compile results for all seven years.
3. Ask for the other columns from people who have those years: see [CONTRIBUTING.md](CONTRIBUTING.md).

2024 is a good year to own: it is the last .NET Framework release and the first with 64-bit ids and the dark theme, so it exercises both sides of most branch points. What it cannot show is behavior on .NET 8 and .NET 10 (2025 and later).

## After each run

1. Update the `Status` line at the top of the card, for example `Ran in Revit 2024 (C#, pyRevit). Compiles 2021-2027. Other years from docs.`
2. If the pattern needed a change to work, change the card and Cards.cs together and note it here.
