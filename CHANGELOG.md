# Changelog

All notable changes to db.Addin Builder. Dates are when the change reached `main`. Evidence levels for every card are in [TESTING.md](TESTING.md); this file lists what changed, not what is proven.

## 0.10.0 - 26 December 2026

The skill now checks a tool in ways an assistant cannot do from memory. This release also holds everything below that is listed as 0.9.0 and 0.8.1, which were never released on their own.

- **API proof** (`scripts/db_api.py`): checks every Revit call in a pyRevit or Dynamo script against the real `RevitAPI.dll` and `RevitAPIUI.dll` of 2021 to 2027. It follows types through variables, loops, functions, `isinstance` and collectors, and reports members that do not exist, wrong arguments, properties that cannot be read (`Name` on types and rooms) or set, Python lists where Revit needs a `List`, missing imports, and calls missing in a target year. It says in which years the script can run. Calls it cannot follow are counted, not guessed. In C# it checks names; the build does the rest.
- **Rehearsal** (`scripts/db_rehearse.py`, `references/rehearsal.md`): runs a whole pyRevit script, with its real windows, on a stand-in for Revit built from the API index. Up to 13 situations: a normal model full of traps, a selection, colleagues' elements, a refused commit, an error halfway, the user backing out of each dialog, an empty model, a second run. It reports what changed, the Undo entries, and a tool that says something Revit did not do. Windows that stay open are played too, with their `ExternalEvent`. What the stand-in cannot play stops with "not rehearsed". `db_finish.py` rehearses the newest button before it packs.
- **Compare With Rehearsal** (`revit-tests/compare_script.py`): one button that asks a real Revit the 28 things the stand-in assumes, and undoes everything.
- The floating window and the docked panel leave out elements that changed in central, not only those a colleague owns: one of them made Revit refuse the whole run. Found by the rehearsal.
- **API lookup:** `db_api.py Viewport.LabelOffset` gives the signature and the years; `db_api.py find <words>` searches.
- `db_finish.py` does not pack a tool with a call that Revit does not have.
- The index is built from the assemblies by the "API index" workflow and `tools/make_api_index.py`. It holds names, signatures and enum numbers only.

## 0.9.0 - 26 December 2026

On `main` only; released as part of 0.10.0.

Common tools in minutes: the assistant starts from a complete tool and changes only what the request needs.

- **Fast path for pyRevit:** `db_new_pyrevit.py --kind rename`, `number`, `sheets`, `set`, `place` or `report` creates a complete tool: rename views, number doors, sheets from an Excel list, set a parameter, place views on a sheet, a model report. It prints the script, what to tell the user and the check for Revit.
- **One engine behind them** (`lib/dbjob.py`): inputs that remember the last value, a preview that follows every key press, borrowing in workshared models, progress with Cancel, one Undo step, Revit's warnings, and a result with a reason for every skipped element. `together=True` changes everything or nothing.
- **The same in C#** (`Job.cs`): `db_new_csharp.py --kind rename` or `number` gives a project with that one button. `report`, `write`, `pick` and `window` work the same way.
- **Views on a sheet** (`lib/dbsheet.py`): the real size of a view on paper with its title, the free area the user drags once per title block, rows without overlaps, what is already on the sheet is avoided.
- **Three ready windows** for pyRevit and C#: a searchable tick list, progress with Cancel that keeps Revit's window closed to clicks, and a result list that copies into Excel and selects the elements in Revit.
- **Excel lists** (`lib/dbxl.py`): reads .xlsx, .xls and .csv by column heading, without Excel, and says when Excel turned a value into a date.
- **Reports** (`lib/dbreport.py`): several checks in one window, with links. A check that fails says so instead of showing "none found".
- **`scripts/db_finish.py`:** the safety check, the zip and the install steps for the user in one command.
- **Less to read:** SKILL.md is about a quarter shorter and starts with the fast path. What to do beyond the skill's scope is in `references/scope.md`.
- Adding a button to an older extension now updates the shared files in `lib/` and keeps the old ones as `.bak`.
- Card 6 starts with the ready call and names a limit of pyRevit's own progress bar: Revit's window stays open to clicks while it runs.
- The dialog starter and the read starter no longer stop with `AttributeError: Name` when a room is among the elements.
- Tests: the windows are used as a person would use them, in real WPF, in IronPython 2.7.12 and in C# on .NET Framework 4.8 and .NET 8. Every starter runs as generated against a stand-in for Revit that rolls back.

## 0.8.1 - 25 December 2026

On `main` only; released as part of 0.10.0.

Views on sheets and a stronger plan review, from a review of a view-placement tool (db.ViewPlacer) that found these points outside the skill's pages:

- **Card 16 Views and sheets** (`references/views-and-sheets.md`): measure a view's size on paper by placing it in a rolled-back transaction with one `Regenerate` per sheet (`GetBoxOutline` plus `GetLabelOutline`), never from the crop box; crop region off; annotation keeps its paper size when the scale changes; scales fixed by a view template, a primary view or a perspective; `CanAddViewToSheet`, legends on many sheets; schedules as `ScheduleSheetInstance`; zones measured from the title block; everything already on the sheet is an obstacle; rotated viewports; `LabelOffset` and `LabelLineLength` from Revit 2022. C# and pyRevit; from docs; C# compiled for 2021 to 2027. The "place views" job on the common jobs page lists these traps.
- Card 11: **sheets with issued revisions** are left out of sheet jobs by default, named in the result, and changed only on an explicit choice (`IssuedRevisions`).
- Card 2: **beyond Undo**. Reload Latest and Synchronize with Central clear the Undo list; layout and bulk tools on live projects save the replaced values by `UniqueId` and offer "Restore last run". Architecture A4: stored references use `UniqueId`.
- Plan review: two standard questions (what a second run does; what is fixed and what moves, with Pinned as the fixed signal), live-project checks, a step that runs and probes a prototype that comes with the plan, an evidence label on every finding (`[skill: page]`, `[probe]`, `[general knowledge]`), and a full audit format when the user asks for a thorough review.
- Verify and resume: an optional lens pass by one reviewer (simplicity, debuggability, live-project safety, inventive).
- Architecture A5: a run record for team tools, validation at the boundary with a rejected list, and result codes turned into words only in the report.
- Ask first: for a sheet or view tool, whether the office lines views up across sheets.
- Card 16, second pass: the crop region check covers only views that have one, so drafting views and legends are no longer left out (`CropReason`); a sheet with two title blocks is reported instead of measured from the first; placeholder sheets; a view that places nothing no longer stops the measuring; on a workshared model the sheets are borrowed before measuring.
- **Revit's light and dark look for every window.** One theme file for pyRevit and C# (`dbtheme.xaml`, `dbtheme.py`, `Theme.cs`): follows Revit's theme, one main button, visible keyboard focus, a dark title bar in C#, and it steps aside in Windows' high contrast mode. The dialog starter shows each element with its value now and after, its button says what it will do ("Set on 39 doors"), and the empty list says why. The floating window no longer stays on top of other programs. Every window is drawn by real WPF in both themes on each push, and both palettes are tested for contrast.
- **How a window should look** (`references/ux-look.md`): names instead of colours, layout rules, a design for every state, which current ideas to take and which to leave. Four new checks in the UI/UX review.
- **Install as a skill:** `dist/db-addin-builder-skill.zip` for Claude.ai, and three lines that put the same skill in Claude Code's skills folder.
- **Check a fact in the open model** (`references/live-model.md`): Autodesk's Revit Public MCP Server (Revit 2027.2 and newer), pyRevit 7's own MCP server (beta), a read-only button for everyone else, and RevitLookup. Which tool answers which question, what the user must agree to, and why a dry run is not safe on a workshared model.
- **pyRevit 7.2.0** read from source: `revit.Transaction` has a `committed` value, the main forms work in CPython, and Esc in `revit.pick_rectangle` returns `None`. The pages say what still has to work in older releases.
- Safety check: `swallowed-error` (a failed write caught and thrown away), `viewport-unchecked`, `cropbox-size`; `forms.ask_for_number_slider`, `forms.show_balloon`, `forms.WPF_COLLAPSED` and other real members are no longer reported as unknown. The new rules were run on the 302 scripts of pyRevit's own tools extension: each `swallowed-error` finding there is a failed write nobody is told about.
- Debugging: automatic tests inside Revit with RevitUnit, and working in a Nice3point template project. Release: when an MSI or an Autodesk bundle fits better than `Install.cmd`.
- SKILL.md section 7 names exactly what ran in Revit (the read starter, cards 2 and 3), and no longer lists subjects that have their own card as covered lightly.
- The skill's description starts with when to use it, so assistants load it for Revit work.
- 16 rule cards, 38 reference pages.

## 0.8.0 - 11 December 2026

Moving to newer Revit years, releasing a tool, and two quiet faults of pyRevit's default Python:

- **Moving a tool to Revit 2025, 2026 or 2027** (`references/migration.md`): one table per year with what changes, who is affected, what to do, and the source and evidence of each row. Covers the move to .NET 8 and .NET 10, the 2025.5 and 2026.5 runtime updates, removed and deprecated API members that reach everyday tools (`BuiltInParameterGroup`, `ElementId.IntegerValue`, slab shape editing, `Curve.Intersect`, rebar hooks, zones), .NET behaviour changes that alter results without an error (`Process.Start`, `Encoding.Default`, number and text formatting), CefSharp, the loading-context settings of the manifest, the all-users folder move in 2027, and the pyRevit and Dynamo release each year needs. Ends with a work list and a check to run in the new year. From docs and from source; not run in Revit 2025 to 2027.
- **Share and release a tool** (`references/release.md`): the route by who receives the tool; sharing a pyRevit extension through a shared folder, the pyRevit command line or a repository; the C# package per Revit year with install, update and remove; the question Revit asks about an unsigned add-in and how signing changes it; code signing with SignTool; a list of checks before every release.
- C# starter: `dotnet build -c R24 -p:PublicRelease=true "-t:Package"` makes the package for other people: optimised, with no `.pdb` file, so no folder names from the build computer leave with the add-in. The package folder is emptied before it is filled. Checked on every push for Revit 2024 and 2027.
- Safety check: `py2-int-division` (two whole numbers divided with `/` in IronPython 2.7: a percentage or average comes out as 0 or rounded down, with no error; counters from `range` and `enumerate`, `len(...)`, `int(...)` and .NET `.Count` are followed) and `py2-json-dumps` (`json.dumps` and `json.dump` fail in IronPython 2.7.12 on accented or non-Latin text).
- Error decoder: 34 messages, adding the `json.dumps` failure, told apart from the same Python error raised by a file opened without an encoding.
- Engine table (`references/tool-versions.md`): `from __future__ import division` gives `1 / 2 == 0.5` in all four engines, run in each on every push.
- SKILL.md routes "moving to a newer Revit year" and "sharing or releasing" to the new pages; the upgrade, version, debugging and architecture pages point to them.
- Test session: T1 says what the end of the report looks like in the reference setup.
- Roadmap: the Revit 2024 test session moves to 0.9.
- New brand identity: the db. mark with the product name in one of three layouts, chosen by the space (two lines, stacked, or a word beside the mark). README header for light and dark themes, social preview, banner and square images are built from the master marks in `assets/brand/mark/` by `tools/make_brand.py`; the rules are in `assets/brand/README.md`.
- README shortened from 320 to 158 lines with the same facts: one install block, a quickstart table, the stage list moved to SKILL.md, and the full "next to be run" list kept in TESTING.md and the test session (#23).
- Wording: the quickstart table has no icons, the independent review steps are rewritten in plain words as a numbered list with the same cases and scoring, and SECURITY.md lists the installer's steps once each.

## 0.7.0 - 1 December 2026

Docked panels, cloud models and an audit of every card, before the release:

- **Card 15 Docked panels**: a panel in Revit's frame like Properties. Registered once at startup with a fixed id (C# `OnStartup`; pyRevit `startup.py` behind `is_registered_dockable_panel`), hidden until opened, tabbed behind the Project Browser, follows the active model through `ViewActivated`, writes through an external event, disabled with no project open. C# and pyRevit; sources from the 2026 API reference, the Developer's Guide and the pyRevit source of 4.8.16 to 7.1.0; C# compiled for 2021 to 2027.
- Complete pyRevit panel in `assets/pyrevit/` (`panel_startup.py`, `panel_ui.xaml`, `panel_open_script.py`), tested with stand-ins (`tests/test_panel.py`), its XAML loaded by WPF in CI, and added to the Revit test download with test T4p.
- Choosing the window: SKILL.md section 1, ask-first question 7, the UI/UX patterns page and PROMPT.md offer no window, a dialog, a floating window or a docked panel, with a suggestion for each. Architecture A2 names the panel as the one thing registered at startup.
- **Cloud models** (Autodesk Docs, BIM 360) on card 5: `doc.PathName` is not a folder; one model name for every user's local copy (`dbcompat.model_key`, C# `ModelKey`). The Excel/CSV round trip now names the model this way, so a file a colleague exported from the same central model is accepted.
- Audit of cards 1 to 14: status lines match TESTING.md (no more "Untested" where the C# compiles or the pyRevit logic is tested); a "Why" section on cards 2, 4, 5 and 6; sources listed on cards 1 to 6; a pyRevit pattern for card 4 (warnings).
- Safety check: `dockable-pane-not-at-startup`, `dockable-pane-random-id`, `dockable-pane-no-guard`; the pyRevit panel functions are known `forms` members.
- Error decoder: 33 messages, adding "The symbol is not active", EditFamily with an open transaction, IFC export with no transaction, a docked panel registered twice and a docked panel asked for with no model open.

Second review of 1 December 2026 (GitHub Copilot), before the release:

- Three new rule cards, the BIM jobs most often asked of an assistant: **card 12 Families** (load or find, reload keeping project values, place an active type, edit and reload with no transaction open, skip in-place families), **card 13 Shared parameters** (find by GUID, restore the user's shared parameter file setting, add categories without losing the existing ones, `BuiltInParameterGroup` for 2021 and `GroupTypeId` from 2022), **card 14 IFC export** (the transaction IFC export needs, rolled back; one 3D view; the office's IFC setup passed through `AddOption`). C# and pyRevit for each, sources on each card, the C# compiled for 2021 to 2027.
- Safety check: `inactive-symbol`, `shared-param-file-changed` and `ifc-export-no-transaction`.
- `ARCHITECTURE.md`: how the skill loads (a short router, cards read only when the task needs them), how the parts connect, and which files are generated from which source.
- Card test form lists every card; README and CONTRIBUTING ask for testers in Revit 2025, 2026 and 2027; the roadmap names what 0.8 and 1.0 bring.
- Interface pages and labels now say UI/UX.

Fixes from the first outside review of 1 December 2026, each checked by a regression test (`tests/test_checker_review.py`).

- Safety check (`db_check.py`): one scanner now separates code, strings and comments, and every rule reads the right one. Words inside a string or a docstring no longer raise or hide a finding; `db-check: skip-file` and `ignore` count only inside real comments.
- New and wider rules: a window's click handler that opens a transaction itself (`write-in-window-event`, also when the file has an ExternalEvent elsewhere); `Task.Factory.StartNew`, `Parallel` and thread timers (`off-thread`); a `DispatcherTimer` or `Dispatcher.BeginInvoke` in a file with no ExternalEvent or Idling handler (`timer-dispatcher`); a thrown-away `Commit()` or `Assimilate()` result in C# and pyRevit (`unchecked-commit`); `ParameterType`, `BuiltInParameterGroup` and the `int` `ElementId` constructor (`removed-api`); area, volume and inch factors (`hard-unit`); `sys.platform == "cli"` (`ironpython-detect`).
- IronPython 2.7: pyRevit scripts are read with Python's own parser. Annotations, keyword-only arguments, bare `super()`, `print(..., end=)`, `open(..., encoding=)`, `os.makedirs(..., exist_ok=)`, `FileNotFoundError`, `enum`, `urllib.request` and more are errors (`py2-call`, `py2-syntax`, `py2-modules`); imports inside `try/except ImportError` are accepted. Python 2 code that does not parse falls back to the line patterns.
- Narrower suppressions: an `#if` hides `IntegerValue` and removed members only inside a block that names a Revit year or version symbol, not `#if DEBUG`.
- Card 2: the C# examples check `Commit()`; the TransactionGroup example accepts the group only when every step was kept, and `doc.Regenerate()` is named for reading new geometry. Card 5: borrow with `WorksharingUtils.CheckoutElements` before writing and write only what Revit returns. Card 6: the C# progress loop checks the commit, closes the window in `finally` and disables Revit's main window while it pumps messages.
- Data exchange: the export writes each editable column with an "(exported, do not edit)" twin and the source model; the import writes a cell only where the user edited it and the model still holds the exported value, reports conflicts, and refuses another model's file, duplicate rows and duplicate headers. Page, samples and test T3 now agree.
- Complete buttons moved into the skill: `assets/pyrevit/modeless_script.py` + `modeless_ui.xaml` (card 1) and `assets/pyrevit/csv_export_script.py` + `csv_import_script.py`.
- Starters: no raw exception text in any message (rule 7); the C# modeless window clears queued work on close; confirmations name the action ("Set Comments on 3 element(s)", "Write 2 change(s)") instead of Yes and No.
- Decoder: the helper is `dbcompat.id_value`; the check for "outside API context" now matches card 1 (switching projects must refuse, not write); its source is the 2026 API reference.
- Revit 2027 install folders: `ApplicationPlugins` and `Application.AllUsersAddinsLocation` added, with Autodesk's source; sources added for the 2025.5 / 2026.5 .NET 10 updates and for the removed `BuiltInParameterGroup` and `ParameterType`.
- The ask-one-question rules live in `references/ask-first.md`; SKILL.md, `beginner.md` and `recipes.md` point to it.
- Benchmark: v0.2 task set (`benchmark/tasks-v0.2.md`, `check_v2.py`); the v0.1 checker accepts `CheckoutElements` (task 7 re-scored).
- The GitHub Action, reusable workflow and pre-commit examples pin `v0.7.0` instead of `@main`.

## 0.6.x - 30 November to 1 December 2026


- Ask first. Before a plan or code for a new tool, the assistant now gets the missing facts one question at a time, says where in Revit the answer is, and suggests an answer when the user does not know. Assumptions are written down and marked "assumed" (`references/ask-first.md`, SKILL.md section 1, PROMPT.md). The tool brief stays as an option for users who prefer to answer everything at once (before, it was the default).
- Scope of the skill, SKILL.md section 7: what it covers in depth, and how the assistant handles anything beyond it or anything that differs on the user's machine: check the official documentation for the exact version, follow it, correct the code, say what changed in one sentence, and build read-only first.
- Tool versions (`references/tool-versions.md`): pyRevit 4.8, 5, 6 and 7 with the Revit years and engines of each, read in the pyRevit source; which code IronPython 2.7.12, IronPython 3.4.2 and CPython 3.8 and 3.12 accept, run by CI in each engine; Dynamo per Revit year from the Dynamo Primer; Visual Studio and .NET SDK per build target from Microsoft's table. Nothing new was run in Revit.
- `dbcompat.environment()` and `dbcompat.environment_note()`: outside the reference setup (Revit 2024, pyRevit 6.5, IronPython 2.7) the starters end their result with one line naming the Revit year, pyRevit release and Python engine, ready to send with a question. In the reference setup nothing is added.
- CI job `engines`: the helpers and starters are parsed and their tests run in IronPython 2.7.12, IronPython 3.4.2, CPython 3.8 and CPython 3.12.
- `db_dyn.py` now names the Revit year for Dynamo 2.5 to 2.12 (Revit 2021 and 2022), from the Dynamo Primer.
- Corrected in `references/pyrevit.md`: the IronPython 3 engine is chosen for the whole pyRevit installation, not per script; `pyrevit.forms` does not work under CPython in pyRevit 5.3.1 to 7.1.0 (from source).
- PROMPT.md: to make room, these were cut or shortened: "A small request gets a small answer", the transaction naming example, "Say what state the model is in after Cancel", `Private=false`, the macro route sentence, "Do not signal errors by colour alone", "OK and Cancel bottom right", the screenshot "not visible" sentence, the examples in the self-check, and part of the non-programmer line. All remain in the skill itself.

- Starters no longer choose the scope silently. With nothing selected, the pyRevit read and write starters and the C# `ReportCommand` and `WriteCommand` now ask: pick now, active view, or whole model, with counts (before, the read starters used the whole model without asking, and the write starters offered only the active view). The earlier Revit runs of the starters used the selection path, which is unchanged; the new question has not been run in Revit (tests T1, T6, T7).

- Clearer stage routing, cross-check and recovery guidance, evidence-based review verdicts, and a reproducible independent evaluation. Guard lists for windows that write and for CSV import.
- Launch polish: the skill description lists every situation it should load for again (the shorter version dropped errors, screenshots, Excel and non-programmers); new stage rows for designing a window and for architecture; a "when stuck" rule in the skill and the paste-in prompt (cross-check for the exact Revit year, two causes, smallest test, continue safe work, keep writes off, leave a status note); review verdicts in plain words (Do not use yet, Try on a test model only, Ready for the tested scope); common error causes back in PROMPT.md; README with the problem, every stage, install, examples, an explicit "not yet tested in Revit" list and a "check it yourself" section; SECURITY.md.
- Card 1 modeless (from PR #10): the C# pattern is tied to the document and values it opened with, rejects stale values and allows one Apply at a time; test T4 rebuilt with both persistence settings and a model-switch check. Not run in Revit yet.

### Added
- Card 11, model traps (`references/model-traps.md`): what a whole-model collector returns that the user did not mean. Linked models (not searched), groups (Revit refuses changes outside group edit mode when the type has more than one instance), design options, demolished elements, pinned elements, shared nested families, and type parameters that change every element of the type. One `ModelReason` function for the skip report. Every fact names its source; the C# compiles for 2021 to 2027; not run in Revit.
- `references/recipes.md`: 13 common jobs, each with the starter to begin from, the cards and the trap particular to that job; a one-message tool brief for vague requests; category names for architecture, structure, mechanical, piping, electrical and documentation. The API members it names are compiled for every year.
- `references/debugging.md`: RevitLookup, Revit Add-In Manager and Revit's journal file, and when to reach for each.
- Finding, reproduced in IronPython 2.7.12 by CI: `json.dumps` fails on text with accented letters ("'unknown' codec can't decode byte"). `dbui.to_json` writes JSON without it; `references/pyrevit.md` lists it under code that assistants usually get wrong.
- Interface kit. `references/ux-patterns.md`: design a dialog from a screen the user already knows (which Revit dialog fits which job, four ready screens as text, a wording table, themes and keyboard, and how to improve a screen with users' feedback). `--kind window` in `scripts/db_new_pyrevit.py`: a dialog (`ui.xaml`) with the scope, one input, a live preview, OK and Cancel, then the same safe write; it remembers the last value. `lib/dbui.py`: the scope question when nothing is selected (pick now, active view, whole model, each with its count), remembered values per user, grouped skip reasons. Not run in Revit yet (test T1w).
- C# starter: `scripts/db_new_csharp.py` and `assets/csharp/starter/`. One project for Revit 2021 to 2027 (.NET Framework 4.8, .NET 8, .NET 10), a new AddInId per add-in, ribbon with light and dark icons chosen from Revit's theme (compiles; not seen in Revit yet), four commands (read only, write, pick, a window that stays open with an external event), `Install.cmd` for handing a build to someone else, and Visual Studio launch profiles per Revit year.
- `references/debugging.md`: build, install and debug a C# add-in; what to check when the button does not appear.
- Reusable workflow `.github/workflows/revit-build.yml`: builds an add-in for every Revit year without Revit installed.
- The safety check as a GitHub Action (`action.yml`) and as a pre-commit hook (`.pre-commit-hooks.yaml`); `pyproject.toml` so `db-check`, `db-decode` and `db-dyn` can be installed with pip.
- Safety check: `--revit-only` leaves out files that do not mention Revit, for repositories that also hold other code. The Action and the hook use it.
- Error decoder: a WPF class and a Revit class with the same name (CS0104), and the MSB3277 version conflict in Revit 2025 and later builds, both from this project's own builds. 28 entries. New evidence level `Reproduced in a build`.
- `revit-tests/TEST-SESSION.md`: the Revit test steps with the expected result of each; `tools/make_test_extension.py` builds the pyRevit test extension, and CI keeps it as a download.
- CI: the starter is generated, built for seven years with warnings as errors, packaged and installed by its own installer; the Revit 2024 package is kept as a download for testing.
- Card 9, picking: Esc during `PickObject` and the other pick methods is an answer, not an error. Covers the two unrelated `OperationCanceledException` types in C#, pyRevit's pick helpers that return `None`, and picking before the transaction. Always-on rule 12.
- Card 10, speed: filtered collectors, no model search or `Regenerate` inside a loop, loop over ids when writing.
- `references/data-exchange.md`: export to and import from Excel or CSV. Rows matched by `UniqueId`, only changed cells written, preview before writing, units through Revit's own parser.
- `assets/pyrevit/dbcsv.py` and `assets/csharp/DbCsv.cs`: small CSV helpers with no dependencies that read each other's files and what Excel saves. Both ran outside Revit (see TESTING.md); the starter generator now puts `dbcsv.py` in `lib/`.
- `references/upgrade.md`: moving a Dynamo graph to pyRevit or C#, or an existing tool to a newer Revit year, by recording what it does first and comparing afterwards.
- `scripts/db_dyn.py`: inventory of a Dynamo `.dyn` graph (version, run mode, inputs, Python nodes with engine and safety check result, Revit nodes, packages).
- Safety check rules: `pick-no-cancel`, `pick-wrong-cancel-type`, `collector-no-filter`, `collector-whole-model`, `collector-in-loop`, `regenerate-in-loop`.
- Error decoder: 4 new entries (cancelled pick, ambiguous `OperationCanceledException`, collector with no filter, `'ascii' codec can't encode` when writing a file), 26 in total. New evidence level `Ran in IronPython 2.7.12`.
- `dbcompat.parse_value`: text for any measured value to Revit's internal number.
- Revit test buttons: `revit-tests/pick_esc_script.py`, `revit-tests/csv_exchange/`.
- CI: the C# CSV helper runs on .NET Framework 4.8 and .NET 8; C# files in `assets/csharp/` are compiled for every Revit year.
- Safety check: `# db-check: ignore <rule>` comments (same line or the comment line above), `ignore-file`, `skip-file` for files that are not Revit code, and `--github` output for GitHub Actions annotations. Suppressed and skipped files are listed in the summary.
- Safety check rule `builtin-param-by-name`: Revit's own parameters looked up by their English name.
- Always-on rule 11: get Revit's own parameters by `BuiltInParameter` and categories by `BuiltInCategory`, because Revit translates their names.
- `dbcompat.find_param`: a parameter by `BuiltInParameter` or by name.
- Beginner card: what not to paste into an AI. README: security and privacy section.
- Issue templates: bug report, card test result, idea.

### Changed
- Starters find Mark and Comments by `BuiltInParameter`. They ran in Revit 2024 before this change and need a re-run (see TESTING.md).
- Card 1 C# example and its compile check use `BuiltInParameter.ALL_MODEL_MARK`.
- The skill's own scripts carry `db-check: skip-file`, so checking the skill folder reports no false faults.

## 28 Nov 2026

### Added
- Error decoder `scripts/db_decode.py` and generated `references/errors.md`: 22 common Revit, pyRevit and build messages with cause, fix, card, check and a source link (#3).
- `references/review.md` (review report ranked by harm, with a verdict), `references/ux-review.md` (20 interface checks with before and after changes), `references/plan-review.md` (build, narrow or use what exists) (#3).
- Skill description triggers on pasted errors, review requests, dialog questions and plan checks; `PROMPT.md` rules 18-21 for chat-only assistants (#5).
- Card 1 modeless test window, `revit-tests/card1_modeless/` (#4).
- `revit-tests/move_up_script.py`, card 3 test button; MIT license; README states only what ran in Revit (#2).
- First Revit runs, Revit 2024.3 with pyRevit 6.5.4: read starter, card 2 and card 3 pass (#2).

### Fixed
- pyRevit `with revit.Transaction(...)` does not report a refused commit (pyRevit source, releases to 7.1.0). The write starter and the pyRevit examples in cards 1 and 2 open `DB.Transaction` and report only after `Committed`; new safety check rule `pyrevit-unchecked-commit` (#2).
- Card 5 pyRevit example checks `GetModelUpdatesStatus` like its C# version (#2).
- `ux-defaults.md` no longer points to a skill that does not exist (#3).

## 27 Nov 2026 - 0.6

- First public structure: SKILL.md stage router, 8 rule cards, version matrix, UX defaults, architecture, beginner and no-install routes; `db_check.py` and `db_new_pyrevit.py`; compile check for Revit 2021-2027; benchmark of 10 tasks; fact audit against the Revit 2026 and 2027 notes and the pyRevit source (#1).
