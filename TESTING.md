# Evidence log

The skill targets Revit 2021 to 2027. Each card earns evidence per year at three levels, and helpers with no Revit in them have a fourth. Never round a level up.

**Preview boundary:** This is an evidence log, not a release sign-off. The read and write starters changed after their runs and need a rerun. No result is recorded yet for the C# add-in loading or running in Revit, worksharing, or a CSV round trip through Excel. The modeless test (T4) was rebuilt in PR #10 and has not been run in Revit. Test only on disposable test models.

| Level | How it is earned | Who |
|---|---|---|
| From docs | Written from Autodesk / pyRevit documentation | Starting point for every cell |
| Compiles | The GitHub "compile" check is green for that year (C# only) | Automatic, on every push |
| Ran in Revit | The card's Verify step was run in that year on a disposable model | Author (2024) and named contributors (other years) |
| Ran outside Revit | A helper with no Revit in it (file handling, plain C#) was run in the stated engine or runtime. Says nothing about Revit | Author; GitHub for the C# helper |

## 1. Compiles (C#) - filled by CI

Result of the GitHub run on 28 Nov 2026 (pull request #7): every year built. This covers the C# in `compile-check/Cards.cs` (cards 1 to 7, 9 and 10, and the data exchange pattern; card 11 and the common jobs members were added on 30 Nov 2026, cards 12 to 15 on 1 Dec 2026, card 16 on 16 Dec 2026) and the helper `assets/csharp/DbCsv.cs`. It does not cover the pyRevit or Dynamo code, or the project file template in the versions card. The earlier run on 27 Nov 2026 (commit b113f83) covered cards 1 to 7.

| | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 | 2027 |
|---|---|---|---|---|---|---|---|
| compile-check/Cards.cs | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| assets/csharp/DbCsv.cs | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| C# starter (generated project) | PASS | PASS | PASS | PASS | PASS | PASS | PASS |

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
| 9 Picking | C# | | | | | | | |
| 9 Picking | pyRevit | | | | | | | |
| 10 Speed | C# | | | | | | | |
| 10 Speed | pyRevit | | | | | | | |
| 11 Model traps | C# | | | | | | | |
| 11 Model traps | pyRevit | | | | | | | |
| 12 Families | C# | | | | | | | |
| 12 Families | pyRevit | | | | | | | |
| 13 Shared parameters | C# | | | | | | | |
| 13 Shared parameters | pyRevit | | | | | | | |
| 14 IFC export | C# | | | | | | | |
| 14 IFC export | pyRevit | | | | | | | |
| 15 Docked panels | C# | | | | | | | |
| 15 Docked panels | pyRevit | | | | | | | |
| 16 Views and sheets | C# | | | | | | | |
| 16 Views and sheets | pyRevit | | | | | | | |
| Data exchange (CSV round trip) | C# | | | | | | | |
| Data exchange (CSV round trip) | pyRevit | | | | | | | |
| UI/UX: dark-theme icon | C# | n/a | n/a | n/a | | | | |
| UI/UX: dark-theme icon | pyRevit | n/a | n/a | n/a | | | | |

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

### 30 Nov 2026 - starters changed again: the scope question

`read_script.py` and `write_script.py` now take their elements from `dbui.choose_scope`. With a selection the behaviour is as tested on 28 Nov. With nothing selected they now ask (pick now, active view, whole model, each with a count) through `forms.CommandSwitchWindow` and `revit.pick_elements`; before, the read starter used the whole model without asking, which is the case that passed on 28 Nov. That question has not run in Revit. The members it uses were checked in the pyRevit source for 6.5.5 and the development branch (From docs). Test T1 steps 1, 1a and 1b cover it.

## 4. Ran outside Revit

Some parts of the skill are plain file handling or plain C#, with no Revit in them. Those can be run for real without Revit. This is its own evidence level: it proves the helper, never the Revit behavior around it.

### 28 Nov 2026 - CSV helper for pyRevit, `assets/pyrevit/dbcsv.py`

- Engine: IronPython 2.7.12, the engine pyRevit 6.5.4 uses, from the official IronPython release, run on Mono 6.8 (Linux), outside Revit and outside pyRevit. Also CPython 3.13.
- Round trip of text with accents, Japanese, commas, quotes, a semicolon, a tab, line breaks and a blank line inside a cell, leading and trailing spaces, `001`, an empty cell and a full-precision decimal: identical after write and read. PASS in both engines.
- The UTF-8 mark is written once, at the start of the file. PASS.
- A file as Excel saves it where the decimal sign is a comma (semicolons, no mark, an empty last row): read correctly. PASS.
- A file in Windows-1252 (Excel's plain "CSV"): refused with the "save as CSV UTF-8" message. PASS.
- A header with separators inside quotes, old Mac line ends, Excel's `sep=;` first line, an empty file: read correctly. PASS.
- Not covered: Windows itself, .NET Framework (Mono stands in for it), a real file saved by Excel, a file locked by Excel, pyRevit's CPython engine. The CSV buttons in `assets/pyrevit/` (test T3) cover the first four when Ajay runs them.

Found while testing, same engine. Each is why `dbcsv.py` is written the way it is:

- `io.open(path, "w", encoding="utf-8-sig", newline="")` with `csv.writer` wrote the UTF-8 mark at the start of every row. Read back, the first cell of each data row began with a stray character.
- Reading a Windows-1252 file with `codecs.open(path, "r", encoding="utf-8-sig")` raised no error. `Tür` came back as `Tr`.
- `open(path, "wb")` with `csv.writer` raised `UnicodeEncodeError: 'ascii' codec can't encode character` on the first non-ASCII cell.
- `open(path, "w", newline="", encoding="utf-8")` raised `TypeError: open() takes at most 3 arguments (4 given)`.
- A file written with `open(path, "wb").write(...)` and no `with` was empty when read straight back.

### 28 Nov 2026 - CSV helper for C#, `assets/csharp/DbCsv.cs`

- Compiled as C# 7.3 with the .NET 8 SDK's compiler and run on .NET 8.0 (Linux); also compiled and run on Mono 6.8. `tests/csharp/CsvTest.cs`: 10 checks, all PASS on both.
- Both directions between the two helpers: `DbCsv.Read` read a file written by `dbcsv.py` under IronPython 2.7.12, and `dbcsv.read_csv` (IronPython and CPython) read a file written by `DbCsv.Write`, cell for cell. PASS.
- Found while testing, .NET 8: `Microsoft.VisualBasic.FileIO.TextFieldParser` dropped a blank line inside a quoted cell (`line2`, blank, `line4` came back as two lines). `DbCsv` therefore has its own small reader.
- GitHub runs `CsvTest` on Windows for .NET Framework 4.8 and .NET 8 on every push (the `csv` job). On pull request #7, 28 Nov 2026: all checks PASS on each (the last one, reading a file from `dbcsv.py`, is run by hand).

### 28 Nov 2026 - the two OperationCanceledException types (card 9)

Checked with the C# compiler and stand-in classes shaped like the documented Revit ones (`Autodesk.Revit.Exceptions.OperationCanceledException : ApplicationException : System.Exception`), no Revit involved:

- A file with both `using System;` and `using Autodesk.Revit.Exceptions;` and `catch (OperationCanceledException)` does not compile: error CS0104, ambiguous reference.
- A file with only `using System;` compiles, and its `catch (OperationCanceledException)` does not catch the Revit type.
- Not covered: that Revit throws that type on Esc (From docs) and the text of its message. `revit-tests/pick_esc_script.py` test A prints both.

### 28 Nov 2026 - Dynamo graph inventory, `scripts/db_dyn.py`

- Run on two graphs from the Dynamo repository, saved by Dynamo 2.7 (IronPython2 node) and Dynamo 4.1 (PythonNet3 nodes): version, run mode, engines, node names and counts read correctly.
- A fresh reviewer with no context read the whole of Phase 2 on 28 Nov 2026 and broke the first version of the new safety check rules and both CSV helpers in several ways; each case is now a test (`ReviewFindings` in `tests/test_tools.py`).
- Not covered: a graph with Revit nodes, package nodes or Dynamo Player inputs saved by a real Dynamo for Revit. The tests use a hand-written graph in the same format for those. Run it on one of Ajay's own graphs before relying on those parts.

### 28 Nov 2026 - C# starter, `scripts/db_new_csharp.py` (GitHub, Windows, pull request #8)

- The generator made a project named "Db Test Addin". It built for Revit 2021 to 2027 with warnings treated as errors: 0 warnings, 0 errors in every year. This is Compiles evidence for the starter's commands (cards 1, 2, 5, 9 and the ribbon and theme code).
- `RevitAPI.dll` and `RevitAPIUI.dll` were not copied into the build output or the package. PASS.
- Revit 2024 build: the `Package` target made the hand-over folder; `Install.cmd` ran on the build machine, copied the add-in to the per-user add-ins folder and wrote the manifest with the full path of the DLL. PASS.
- The default build takes the Revit API from an installed Revit. No Revit is installed on GitHub's machines, so for 2024 and 2025 the two API files were placed in a folder laid out like an installed Revit, and the project was built the default way with `-p:DeployToRevit=true`, the command Visual Studio's F5 runs. It built with 0 warnings and wrote the manifest with the full path; the API files were not copied into the add-in folder. Before the files were placed, the build stopped with the plain message "Revit <year> is not installed on this computer". PASS. This is a stand-in for an installed Revit, not one; a build on a machine with Revit installed is still to be done.
- The first default build for 2025 stopped with MSB3277 (conflicting versions of `System.Drawing` and `Microsoft.VisualBasic`): Revit's API files use Windows Forms as well as WPF. Adding `UseWindowsForms` to the project removed it; all seven years still build with 0 warnings. The message is decoder entry `msb3277-revit-desktop`. The build that takes the API from NuGet had not shown this.
- A fresh reviewer read Phase 3 on 28 Nov 2026 and found faults in the installer (special characters in user names), the generator (names that clash with classes) and the hook (it treated all Python and C# as Revit code). They are fixed; the generator and hook cases are tests.
- First build attempt failed with CS0104: `TextBox` exists in both WPF and `Autodesk.Revit.UI`. Fixed with a `using` alias; the message is now decoder entry `ambiguous-wpf-revit`.
- Not covered: loading the add-in in Revit, the unsigned add-in question, the four commands, F5 in Visual Studio. The package `DbTestAddin-Revit2024` from the build is what Ajay installs to test them.

### 28 Nov 2026 - safety check as an Action and a pre-commit hook

- `pre-commit try-repo` installed the hook from this repository and ran it: a clean pyRevit file passed, a file with a transaction in a loop stopped the commit. Run locally (Linux) and on GitHub. PASS.
- The GitHub Action ran on the skill's own starter files in strict mode. PASS.
- Not covered: the annotations as they appear on a pull request in another repository; the hook on Windows.

### 30 Nov 2026 - interface kit (`dbui.py`, the `--kind window` starter)

- `dbui.py` (counts, scope choices, grouped skip reasons, remembered values with accents, a damaged settings file, a folder that cannot be written): CPython 3 on Linux, PASS (`tests/test_ui_kit.py`, `tests/ipy_dbui.py`). IronPython 2.7.12: run by the `ui-kit` job on GitHub (Windows); see the Checks run of the commit for the result.
- `window_script.py` itself, run with pyRevit, Revit and WPF replaced by stand-ins: OK writes once in one transaction and remembers the value; Cancel opens no transaction and writes nothing; OK is off when nothing would change; the preview follows the typed value and is cut at 200 rows; no scope means no window. PASS. Stand-ins prove the script's own logic, not WPF or Revit.
- `window.xaml`: loaded by WPF's own XAML reader on GitHub (Windows), every control the script uses found, OK is the default and Cancel the cancel button (`ui-kit` job).
- C# `Tools.Targets` (three choices, pick with Esc handled) and `ReportCommand`: Compiles for 2021 to 2027 through the starter build.
- Finding from the IronPython run: the first version of `Settings` used `json.dumps`, and the save failed on the value `Geprüft` with "UnicodeDecodeError: 'unknown' codec can't decode byte 0xfc" (the helper caught it, so a tool would have carried on without remembering the value). CPython 3 did not show it. `Settings` now writes with `dbui.to_json`; the test keeps checking that `json.dumps` still fails there, so the note in `references/pyrevit.md` stays true.
- Not covered: everything inside Revit. Whether `CommandSwitchWindow` shows the three choices as written, how the dialog looks in Revit's dark and light theme and at 125% and 150% scaling, focus and Enter and Esc in the real window, the `TaskDialog` command links. Tests T1, T1w, T6 and T7.

### 30 Nov 2026 - Python engines and tool versions (pull request #16)

- CI job `engines` on GitHub (Windows): IronPython 2.7.12, IronPython 3.4.2, CPython 3.8.10 and CPython 3.12.10. In each one: the six pyRevit starters and helpers parse (`tests/parse_assets.py`); the environment check of `dbcompat.py` runs with pyRevit replaced by stand-ins (`tests/ipy_env.py`); the `dbui.py` helpers run (`tests/ipy_dbui.py`); and a probe records which code the engine accepts (`tests/engine_probe.py`). PASS in all four.
- The engine table in `references/tool-versions.md` is those probe results. The probe compares the table with the engine on every push and fails if they differ.
- Finding from the first run: IronPython 3.4.2 reports `sys.platform` as `win32`; IronPython 2.7.12 reports `cli`. The first version of `dbcompat.engine_name()` tested `sys.platform` and called IronPython 3.4.2 "CPython". It now reads `sys.version`, which is how pyRevit itself tells the engines apart from 5.3.1 on.
- Recorded by the probe: `json.dumps` on accented text fails only in IronPython 2.7.12; IronPython 3.4.2 accepts f-strings, type hints and `pathlib`, and refuses `async def` and the walrus operator; `1 / 2` is 0 only in IronPython 2.7.12.
- pyRevit facts on the page (Revit years, engines, `forms` under CPython, member names) were read in the pyRevit source at tags 4.8.16, 5.3.1, 6.5.5 and 7.1.0. From source: it shows that a file or member exists in that release, nothing about behaviour.
- Dynamo per Revit year: the Dynamo Primer's Host Integration Map. Visual Studio and .NET SDK per target: Microsoft's version table. From docs.
- Not covered: everything inside Revit. No pyRevit release other than 6.5.4 has run these starters, and no engine other than IronPython 2.7.12. The line the starters add outside the reference setup (`dbcompat.environment_note()`) has not been seen in Revit; in Revit 2024 with pyRevit 6.5 and IronPython 2.7 it adds nothing, and that also needs one look (test T1).

### 30 Nov 2026 - card 11 (model traps) and the common jobs page

- Written from Autodesk's API reference (2026) and Revit help; the sources are listed on the card. From docs.
- The C# of card 11 (`ModelReason`, `LinkCount`, `UsersOfType`) and the API members named in `references/recipes.md` (`Viewport.CanAddViewToSheet`, `ViewSheet.Create`, `Document.GetWarnings`, `Document.Delete` returning the removed ids, PDF export from Revit 2022, 26 `BuiltInCategory` names): Compiles for 2021 to 2027 in `compile-check/Cards.cs`.
- Not run in Revit: every behaviour on card 11. No test button exists yet. The card's Verify section is the test to build: a group placed twice, a demolished door, a door in a secondary design option, a pinned door, a linked model.
- Two statements on the card are marked as the author's understanding with no source: parameter writes on pinned elements, and "values can vary by group instance".

### 1 Dec 2026 - review fixes (0.7.0)

- Safety check: 21 regression tests from the outside review (`tests/test_checker_review.py`), one per case the review broke the check with, plus the benchmark v0.2 checker. All pass outside Revit.
- Starters changed after their Revit runs again: the write confirmations now name the action instead of Yes and No, error messages no longer show exception text, and the C# modeless window clears queued work on close. Tests T1, T3, T7 and T9 cover them; T3 and T7 in `revit-tests/TEST-SESSION.md` now name the new buttons.
- New buttons `assets/pyrevit/modeless_script.py` and the CSV export and import with the exported-value guard: callbacks run with stand-ins (`tests/test_modeless.py`); not run in Revit. The CSV buttons are the ones test T3 installs.
- Card 5 `CheckoutElements`, card 6 disabled main window, card 2 group example: compile in `compile-check/Cards.cs` (CI); not run in Revit.
- Benchmark v0.2 on Claude Sonnet 5.5: static check 10 of 10 with the skill, 4 of 10 without ([results](benchmark/results/2026-12-01-claude-sonnet-5.5/README.md)). Static only.

### 1 Dec 2026 - cards 12, 13 and 14 (families, shared parameters, IFC export)

- Written from Autodesk's API reference (2026), the Revit API Developer's Guide, the Autodesk Platform Services blog and the pyRevit 6.5.5 source; each card lists its sources. From docs.
- The C# of the three cards: Compiles for 2021 to 2027 in `compile-check/Cards.cs` (CI). Card 13 uses `BuiltInParameterGroup` for 2021 and `GroupTypeId` from 2022.
- Safety check: three new rules (`inactive-symbol`, `shared-param-file-changed`, `ifc-export-no-transaction`); each card's wrong code is caught and its right pattern is clean (`tests/test_tools.py`).
- Not run in Revit: every behaviour on cards 12 to 14.

### 1 Dec 2026 - card 15 (docked panels), cloud models, and the audit of cards 1 to 14

- Card 15 written from Autodesk's API reference (2026), the Revit API Developer's Guide, the Autodesk forum and the pyRevit source of 4.8.16, 5.3.1, 6.5.5 and 7.1.0. From docs. C#: Compiles for 2021 to 2027 in `compile-check/Cards.cs` (CI).
- `assets/pyrevit/panel_startup.py` runs outside Revit with stand-ins (`tests/test_panel.py`): registered once across a reload, Apply disabled with no project or a family open, the model name follows `ViewActivated`, the work runs on the model active when Revit runs it, one request at a time, a refused request re-enables Apply. `panel_ui.xaml` is loaded by WPF in CI. It parses in IronPython 2.7.12, IronPython 3.4.2, CPython 3.8 and 3.12. Not run in Revit; test T4p is written.
- `dbcompat.model_key` (central or cloud path for workshared and cloud models) runs with stand-ins in every engine (`tests/ipy_env.py`); the CSV round trip uses it, so an export by a colleague from the same central model is accepted. Not run on a workshared or cloud model.
- Card 4 has a pyRevit pattern; cards 1 to 6 have their sources listed. Checker: `dockable-pane-not-at-startup`, `dockable-pane-random-id`, `dockable-pane-no-guard`. Decoder: five messages for cards 12, 14 and 15.

### 11 Dec 2026 - 0.8.0: migration and release pages, two IronPython checks, public release build

- `references/migration.md` (moving a tool to Revit 2025, 2026 or 2027) and `references/release.md` (sharing and releasing a tool): From docs and From source; every row names its source. Nothing on either page was run in Revit 2025, 2026 or 2027. The C# they point to (starter, cards) is the code that already compiles for 2021 to 2027.
- Safety check `py2-int-division` and `py2-json-dumps`, decoder entry `json-dumps-non-ascii`: the behaviour behind them is run on every push in IronPython 2.7.12 outside Revit (`tests/engine_probe.py`: `1 / 2` is 0, and 0.5 after `from __future__ import division`; `tests/ipy_dbui.py`: `json.dumps` fails on accented text, with "'unknown' codec can't decode byte 0xfc" for a u-umlaut and "'ascii' codec can't encode character" for a Chinese character; both messages are read from the run of 11 Dec). The rules themselves: 6 tests in `tests/test_tools.py`, and the skill's own starters and helpers stay clean under them.
- C# starter, `-p:PublicRelease=true`: on GitHub's Windows machines, for R24 and R27, the package is built over a debug build and checked: no `.pdb` file in the package, no `.pdb` path inside the DLL, installer and manifest present. Not loaded in Revit.
- Test T1 in `revit-tests/TEST-SESSION.md` now says what the end of the report looks like in the reference setup (no "Running in" line).

### 16 Dec 2026 - 0.8.1: card 16 (views and sheets) and the plan review changes

- Card 16 written from Autodesk's API reference (2021, 2024 and 2026), The Building Coder and the Autodesk forum, after a plan review of a view-placement tool found these points from general knowledge instead of from a page. From docs. C#: in `compile-check/Cards.cs` for 2021 to 2027 (CI). `LabelOffset` and `LabelLineLength` exist from Revit 2022 and are named in the card, not used in its code.
- Card 11: sheets with issued revisions (`IssuedRevisions`, C# and pyRevit). From docs.
- Card 2: restoring a run after the Undo list is gone. Plan review: second run, fixed or movable, evidence labels, full audit format, prototype probes. Verify-and-resume: lens pass. Architecture: run record, validation at the boundary, result codes. Ask first: alignment across sheets. Ways of working, not test results.

### 24 Dec 2026 - 0.8.1: card 16 second pass, live model page, pyRevit 7.2.0

- Card 16: `CropReason`, one title block or none, placeholder sheets, an empty placement. C#: in `compile-check/Cards.cs` for 2021 to 2027 (CI). Not run in Revit. That borrowing during a change clears the Undo history is taken from pyRevit's documentation, not observed here.
- `references/live-model.md`: from the pyRevit 7.1.0 and 7.2.0 documentation and server source. No MCP run was made. Its read-only script passes the safety check; not run in Revit.
- pyRevit 7.2.0 (tag of 23 December 2026): Revit years, engines, `committed`, `pick_rectangle` and the forms available in CPython were read in the source.
- RevitUnit, the Nice3point templates and the MSI and bundle routes: from those projects' own documentation; not run or built here.
- Safety check: `swallowed-error`, `viewport-unchecked` and `cropbox-size` each have tests for the fault and for correct code (`tests/test_tools.py`).

### 26 Dec 2026 - 0.10.0: outside review

A fresh reviewer (Claude Opus, no earlier context) wrote about 60 scripts and tried to break both tools. Verdict: do not publish as it was. 25 findings, among them: `from Autodesk.Revit.DB import *` failed in 2024 to 2027, "pick until Esc" never ended, ordinary Python 2 forms were called errors, and a number set into a text parameter was missed. A second look at the fixes found twelve more points, the most serious an invented member under `except Exception` that was packed as proved. All were worked on the same day; `OutsideReview` in `tests/test_rehearse.py` and new cases in `tests/test_api.py` keep them fixed. The reviewer's 130 scripts were run again after the last change. New Python 2 forms can still turn up; they end in "not checked" or "not rehearsed".

### 26 Dec 2026 - 0.10.0: rehearsal

- `tests/test_rehearse.py`: each fault with the correct code beside it, and every pyRevit starter through every situation without an error. Outside Revit; nothing here was compared with a real Revit run yet.
- It found a fault in this skill's own dialog and read starters: `.Name` on a room (fixed in 0.9.0).
- On the saved benchmark answers (pyRevit tasks only): 2 answers without the skill report deleted sheets or templates that Revit did not delete, none with the skill. Several tasks end before a change because the small model has nothing for them, so this is not a score.
- Floating windows are played with their `ExternalEvent`: the modeless starter and the two saved benchmark answers for that task run to the end. This found that the floating window and the docked panel did not check for elements changed in central (fixed).
- `revit-tests/compare_script.py` asks 28 questions about the assumptions; all 28 give the expected answer in the stand-in. Nobody has run it in a real Revit yet; testers are welcome (test T0).
- Checked against Autodesk's documentation on 26 Dec 2026: a change outside a transaction raises, and so does a transaction started from a modeless dialog (Developer's Guide, Transactions); moving a pinned element raises `InvalidOperationException` (`ElementTransformUtils.MoveElement`); deleting one gives a warning (`Element.Pinned`); setting a read-only parameter raises (`Parameter.Set`). From users' reports on Autodesk's forum only: elements a colleague owns roll back the whole transaction without an error the script can catch; the scale is read-only under a view template. Not documented: what `Set` with the wrong type returns (the stand-in says False and notes it).
- By hand, from documentation and pyRevit's source: `Commit()` refusing on others' elements, `forms.alert(exitscript=True)`, pyRevit's silent refused commit.

### 26 Dec 2026 - 0.10.0: API proof

- `scripts/revit_api.xz`: read from the NuGet packages of RevitAPI.dll and RevitAPIUI.dll (2021.1.100, 2022.1.80, 2023.1.90, 2024.3.60, 2025.4.60, 2026.4.10, 2027.4.0). 2,783 types.
- `db_api.py check` on pyRevit's `extensions` folder (commit e6d0114, 25 Dec 2026): 520 files, 9,620 uses proved, 8,211 not traced (many of them Windows and .NET names), 3 errors and 2 warnings; one warning is a fallback the author handles and is not counted. On two public extension collections (169 files): 6,202 proved, 2,686 not traced, 8 errors. All 12 are calls that cannot work on reading the code; some sit inside a `try` that hides them. None was reproduced in Revit.
- An earlier count held that handled fallback as a fault. The outside review found the rule, and it was changed before these numbers.
- On the saved benchmark answers, with and without the skill, it found no invented member: a strong assistant rarely invents one on common requests. How much it helps on unusual ones is not measured.
- That a Python list is refused for `ICollection` and accepted for `IList` is read in IronPython 2.7's source (`ConversionBinder.cs`).
- C#: only `Type.Member` names. `tests/test_api.py` has each fault and the correct code beside it.

### 24 Dec 2026 - 0.8.1: the window theme

- `dbtheme.apply` and the four windows run in IronPython 2.7.12 with real WPF on GitHub (Windows), outside Revit (`tests/ipy_windows.py`): the theme loads and is not added twice, the preview shows Python rows, headings stand above their columns, no button is cut off at the smallest size. Drawn in light and dark; the pictures are the `ui-screenshots` download of each Checks run and were looked at once by eye.
- Contrast of both palettes: 4.5:1 for text, 3:1 for field edges (`tests/test_ui_kit.py`).
- `Theme.cs`: Compiles for 2021 to 2027 through the starter build. Not opened in Revit.
- `references/live-model.md`, Autodesk's server: from Autodesk's help and announcement. No run was made.
- Not covered: Revit's own theme switch with a window open, the title bar, high contrast, pyRevit 7.2.0's own colours under this theme. Tests T1w, T4 and T7.

### 24 Dec 2026 - the tick list, and windows used as a person would

- `tests/ipy_flows.py`, IronPython 2.7.12 with real WPF on GitHub (Windows), outside Revit, with invented model data: `window_script.py` from start to end (typing, the main button, Cancel) and `dbpick.choose` (search, Check all, a click on a box, Space on several rows, a row that cannot be chosen, closing the window). pyRevit's `WPFWindow` is replaced by a class that loads the XAML with `wpf.LoadComponent`, as pyRevit does.
- Not covered: Revit itself and pyRevit's own window class.

### 26 Dec 2026 - 0.9.0: complete starters, measured with and without the skill

One assistant (Claude Sonnet 5.6), one run per task and version, in the same workspace; the tokens are the total the workspace reported, including its own start-up text. Nothing was run in Revit, and the result was judged by reading and the safety check. Too small for a public number.

| Request | No skill | 0.8.1 | 0.9.0 |
|---|---|---|---|
| Rename views | 75k, 75 s | 120k, 88 s | 83k, 33 s |
| Doors without a Mark | 77k, 79 s | 116k, 87 s | 84k, 36 s |
| Sheets from Excel | 80k, 98 s | 146k, 148 s | 75k, 22 s |
| Health report | 76k, 73 s | 108k, 109 s (early 0.9) | 80k, 38 s |
| Views on a sheet | 76k, 79 s | 119k, 103 s (early 0.9) | 81k, 31 s |
| Renumber sheets, C# | 76k, 77 s | 118k, 76 s (early 0.9) | 86k, 34 s |
| Levels and plans from Excel (no starter) | 80k, 99 s | 95k, 73 s (early 0.9) | 85k, 62 s |
| Room number into doors (no starter) | 71k, 54 s | 95k, 53 s (early 0.9) | 93k, 59 s |

- The starters and pages were improved after seeing these requests, so the last column is not a test on unseen work, except where a row had no starter.
- Every starter runs as generated against a stand-in for Revit that rolls back (`tests/test_job.py`): refused names, swapped names, blocked and borrowed elements, a refused commit, Cancel, all or nothing, the sheet layout on 4,000 random cases.
- `dbjob`'s window: real WPF in IronPython 2.7.12 (`tests/ipy_flows.py`). `Job.cs`'s window: .NET Framework 4.8 and .NET 8 (`tests/csharp/ScreensTest.cs`). `Job.cs` compiles for 2021 to 2027; its run inside Revit has no test.
- `dbxl` reads a real .xlsx in IronPython 2.7.12 with xlrd 1.1.0 and the one-line change pyRevit makes to it (`tests/ipy_excel.py`). The same version is in pyRevit 4.8.16, 6.5.5, 7.1.0 and 7.2.0 (read in the source).
- An outside review of the new code (a model that had not seen it) gave ten findings. All ten are fixed: older `lib/` files, names of types and rooms in IronPython, elements that changed in central after the first check, an empty box that emptied a parameter, C# errors that undid the whole run, row numbers of a CSV, and four smaller ones.
- Not covered: Revit itself, the drag box, placing on a real sheet, worksharing with two users.

### 25 Dec 2026 - progress and result windows, and the three windows in C#

- `dbprogress.run` and `dbresult.show` in `tests/ipy_flows.py` (IronPython 2.7.12, real WPF on GitHub, outside Revit): a short job opens no window; the count follows the work; Cancel and the X stop after the current item; an error in the work closes the window and comes out; reasons are grouped; all or only the marked rows are returned; an empty list gives a small window. The progress window was really modal in these runs.
- `Screens.cs`: Compiles for 2021 to 2027 through the starter build. The same checks ran in C# on .NET Framework 4.8 and .NET 8 (`tests/csharp/ScreensTest.cs`), outside Revit, with no owner window.
- The pictures were looked at once by eye, light and dark.
- That a modal window disables the other windows of its thread was read in the WPF source, not observed with Revit's window.
- Not covered: Revit itself, a run inside an open transaction, the Esc key in the progress window, .NET 10 (Revit 2027).

## Revit tests waiting for a session (Phase 2 and 3)

The steps, with the expected result of each, are in `revit-tests/TEST-SESSION.md`. GitHub builds both downloads on every push: `MyTools-pyRevit-tests` (from `tools/make_test_extension.py`) and `DbTestAddin-Revit2024`.


| Test | Files | What it settles |
|---|---|---|
| Card 9, Esc during a pick | `revit-tests/pick_esc_script.py` (tests A, B, C) | The exception type and message text Revit gives on Esc; that the handled pattern and `revit.pick_element` end quietly |
| Data exchange | `assets/pyrevit/csv_export_script.py`, `csv_import_script.py` | The whole round trip through a real Excel: accents, `001`, sorted rows, the preview, only changed cells written, one Undo entry, a file open in Excel |
| Interface kit | the **Set With Window** button (`--kind window` starter), and the scope question in both starters | Test T1w and T1 steps 1 to 1b: the dialog opens, previews, Enter and Esc, remembered value, OK greyed out, one Undo entry, readable in the user's theme |
| Card 11, model traps | none yet | Whether each trap behaves as the documentation says, and the exact messages Revit shows for groups |
| Card 10, speed | none yet | Needs a large model and timings before and after |
| Card 15, docked panel | the **Open Panel** button and the extension's `startup.py` | Test T4p: opens tabbed, names the model, writes to the active model only, disabled with no model, survives a pyRevit reload, remembers where it was docked |
| Card 16, views and sheets | none yet | Its Verify section is the test to build: a measured size equal to a hand-placed viewport with no Undo entry, crop off reported, a template scale kept, title block and notes avoided, an issued sheet left alone |
| Cards 12 to 14: families, shared parameters, IFC export | none yet | Each card's Verify section is the test to build: an inactive type placed, a reload that keeps project values, the shared parameter file setting unchanged, an IFC export with no Undo entry |
| C# starter | the `DbTestAddin-Revit2024` package built by GitHub | The add-in loads in Revit 2024; the four commands behave as the Verify list in `references/debugging.md` says (cards 1, 2, 9 in C#) |

### Modeless safety follow-up

- Outside Revit: the test extension generator packages identical T4 Python and XAML with opposite explicit YAML persistence settings. Mocked entry-point tests check the effective flag, double Apply, non-accepted Raise, model switch or close, no-op, and the built-in Comments target.
- Not run in Revit: T4 on the target pyRevit loader, the effect of non-persistence, native Undo, and the two-document Card 1 walkthrough. Do not replace these results with a clean safety check.

## Author's plan with Revit 2024 only

1. Fill the whole 2024 column. Suggested order: cards 2, 3, 8, 1, 9, data exchange, 4, 6, 7, 10, then 5 (needs two sessions on a workshared model).
2. Push to GitHub and read the compile results for all seven years.
3. Ask for the other columns from people who have those years: see [CONTRIBUTING.md](CONTRIBUTING.md).

2024 is a good year to own: it is the last .NET Framework release and the first with 64-bit ids and the dark theme, so it exercises both sides of most branch points. What it cannot show is behavior on .NET 8 and .NET 10 (2025 and later).

## After each run

1. Update the `Status` line at the top of the card, for example `Ran in Revit 2024 (C#, pyRevit). Compiles 2021-2027. Other years from docs.`
2. If the pattern needed a change to work, change the card and Cards.cs together and note it here.
