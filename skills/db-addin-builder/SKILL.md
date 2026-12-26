---
name: db-addin-builder
description: Use for any Autodesk Revit tool or Revit API code - a pyRevit script, button or bundle, a C# add-in, a Dynamo graph, a Revit dialog or form, a .csproj or .addin file - to plan, design, build, fix, review or release it. Makes tools safe inside Revit - one undo step, project units, no modeless crashes, worksharing skips, light and dark windows, correct builds per Revit year. Also when deciding whether a Revit tool is worth building, or checking a plan or an add-in's architecture; when a Revit tool crashes, freezes, is slow or misbehaves, or an error is pasted from Revit, pyRevit, Dynamo, Visual Studio or a build; when reviewing a Revit tool, script, pull request, or a screenshot of its dialog or ribbon, or designing its UI/UX; when a tool reads or writes Excel or CSV; when continuing work on an existing tool or moving a Dynamo graph or old tool to pyRevit, C# or a newer Revit year; and when an architect or BIM coordinator with no coding background wants to build a Revit tool with AI.
---

# db.Addin Builder

Rule cards for the faults that general coding knowledge misses in Revit, and ready parts so that a good tool takes minutes. Work with as little reading as the job allows: open only the pages it needs, never `lib/` or `assets/` files you only call, and do not write test harnesses for parts that come from this skill. Only a run in Revit proves a tool, so end with the check to run there.

## Fast path: a common pyRevit tool

| The user wants | `--kind` |
|---|---|
| Rename views, sheets, types | `rename` |
| Number doors, rooms, grids; fill empty Marks | `number` |
| Create sheets, levels or views from Excel or CSV | `sheets` |
| Set, copy or work out a parameter on many elements | `set` |
| Place or arrange views on a sheet | `place` |
| A report, a model health check, a list of what is wrong | `report` |

1. `python scripts/db_new_pyrevit.py --out <folder> --button "<Name>" --kind <kind> --tooltip "<one sentence>"` creates a complete tool and prints its script, what to tell the user, and the check for Revit.
2. Change only what the request needs in that `script.py`. The printed texts describe the starter: when the tool makes something else (levels, not sheets), change them too. If the script does not show how, read references/quick-build.md, nothing else.
3. `python scripts/db_finish.py <folder>` runs the safety check, compares the Revit calls with the real API, rehearses the tool on a stand-in model, makes the zip and prints the install steps for the user.
4. Send a short message: the zip, those steps, the choices you made, and the check for Revit, to be done on a copy of a model first.

If one open point changes the result (the order of numbering, for example), ask that one question first. When nobody can answer, keep the starter's default and say so. For these jobs skip everything below.

## 0. Any other request: start where the user is

Do the stage they asked for. Do not walk them back through earlier ones.

| They bring | Do this |
|---|---|
| A problem or idea, no code | Get the missing facts, one question at a time (references/ask-first.md), then references/plan-review.md: Build, Narrow or Use what exists |
| A described tool or a written plan | references/plan-review.md steps 4 to 6. One page, an evidence label on each finding; the full audit only when asked |
| A window, dialog or ribbon layout to design (UI/UX) | references/ux-patterns.md: start from a screen the user already knows and show it as text before coding. Score the draft with references/ux-review.md. Its look: references/ux-look.md |
| A tool for a team, or a question about structure | references/architecture.md: size the tool first, then only the checks for that size |
| A tool half built, or one to extend | Follow the command from its button to every model change. Write down what it does today, keep the choices made, change the smallest part that does the job |
| A clear request | Sections 1 to 6 below |
| Code that fails, or an error message | Get the full error text, Revit year, engine or runtime, and what was selected. Decode it first: `python scripts/db_decode.py -`, or references/errors.md. Find the first point where behavior leaves the intent, match it to a card, change only what the fix needs |
| Working code to review | references/review.md. Edit the code only if asked |
| A screenshot or the code of a dialog, message or button | references/ux-review.md: exact before and after changes. Edit the code only if asked |
| A Dynamo graph or an old tool to move, or a newer Revit year | references/upgrade.md (`python scripts/db_dyn.py graph.dyn` lists a graph); for Revit 2025 to 2027 also references/migration.md |
| A finished tool to share | references/release.md. State which Revit years have real evidence |

- Read what they supplied before asking anything. Never fill a gap silently, and never rewrite working parts they did not ask about.
- If an earlier fault makes a write unsafe (it can target the wrong model, for example), explain it and keep the write off until it is fixed.
- A small request gets a small answer.
- **When stuck** (an error you cannot explain, a fix that did not work, a fact you are not sure of): do not guess and do not repeat the attempt. Follow references/verify-and-resume.md, keep writes to the model off until the doubt is settled, and say what is known, what is not, and the next check. The same page has the format for a handover or a second opinion.

## 1. Establish the target before a plan or code

Find these in the project first (`.csproj`, `.addin`, `bundle.yaml`, the first line of `script.py`), then ask for what is still missing as references/ask-first.md says; it also holds what to suggest. A fix, a review or a one-line change needs only the fact it depends on.

- Where it will run: C# add-in, pyRevit, a Dynamo Python node or a macro. If the user cannot install software: references/no-install.md.
- Revit years, lowest and highest. For "any version", propose a range and say which years have no evidence.
- The pyRevit version and Python engine, the Visual Studio or .NET SDK, or the Dynamo engine: references/tool-versions.md.
- Window type: none, modal dialog, floating window, or docked panel. When unsure, the modal dialog.
- Whether it writes, to how many elements, in which scope (selection, active view, whole model).
- Who is asking. For someone who knows Revit but not code, read references/beginner.md first and follow it.

Then write the target line from references/ask-first.md, every assumption marked "assumed". If nobody can answer, use the suggested answer and keep writes to the selection until it is confirmed.

## 2. Open the cards the task needs

| The task involves | Read |
|---|---|
| A window that stays open, or any API call from a button click, timer, Task or thread | references/threading.md |
| A docked panel or dockable pane (like Properties or the Project Browser), `IDockablePaneProvider`, `RegisterDockablePane`, pyRevit `WPFPanel`, or a tool kept open all day | references/docked-panels.md |
| Any write to the model, or a way to restore a run after the Undo list is gone | references/transactions.md |
| A length, area, angle or other measured value shown to or typed by the user | references/units.md |
| Batch writes that can raise Revit warnings | references/failures.md |
| Models that may be workshared, cloud models (Autodesk Docs, BIM 360), or a file path built from `doc.PathName` | references/worksharing.md |
| More than about 200 elements, or any run over 2 seconds | references/progress-cancel.md |
| The user picks or clicks elements, points or faces in Revit while the tool waits | references/picking.md |
| Changing a tool made with the fast path | references/quick-build.md |
| A tool that is slow, a model with many elements, any `FilteredElementCollector`, or `Regenerate` | references/speed.md |
| A common job (renumber, set or copy a parameter, sheets from a list, rename views, place views, batch export, delete or purge, health report), a vague request, or elements of structure or MEP | references/recipes.md |
| "All" elements of a kind from the whole model, a count that must match a schedule, groups, linked models, design options, phases, pinned elements, nested families, a type parameter, or sheets that may already be issued | references/model-traps.md |
| Reading or writing Excel or CSV, or exporting a list and importing it back | references/data-exchange.md |
| Loading, reloading, placing or editing a family, `FamilySymbol`, `NewFamilyInstance`, `EditFamily`, or a family document | references/families.md |
| Shared parameters, a shared parameter file, adding a parameter to categories, project parameters, or a parameter found by GUID | references/shared-parameters.md |
| Exporting to IFC, IFC export settings, or a batch IFC export | references/ifc-export.md |
| Placing, measuring or arranging views on sheets, viewports, view titles, schedules or legends on sheets, title blocks, view scale, or a sheet layout tool | references/views-and-sheets.md |
| Moving a Dynamo graph to pyRevit or C#, or an existing tool to a newer Revit year | references/upgrade.md |
| More than one Revit year, "any version", or a member that may not exist in the target year | references/version-matrix.md |
| Moving a tool to Revit 2025, 2026 or 2027, a new Revit year or Revit update in the office, .NET 8 or .NET 10, or a tool that "worked last year" | references/migration.md |
| A pyRevit version, a Python engine (IronPython 2.7, IronPython 3, CPython), a Dynamo version, or which Visual Studio or .NET SDK a build needs | references/tool-versions.md |
| A new tool, a vague request, or any fact about the user's setup you would otherwise guess | references/ask-first.md |
| A .csproj, .addin manifest, build per Revit year, ElementId numbers | references/versions.md |
| Starting a C# add-in, building or installing it, an add-in that does not appear in Revit, breakpoints, automatic tests inside Revit | references/debugging.md |
| Sharing a tool with a colleague, a team or an office, a release or installer, the unsigned add-in question on first start, or code signing | references/release.md |
| Any pyRevit script, bundle or form | references/pyrevit.md |
| Any dialog, message, ribbon button or icon | references/ux-defaults.md |
| Designing or building a dialog or window (UI/UX), choosing its layout or wording, a tool that needs input from the user, or feedback from users about a screen | references/ux-patterns.md |
| A tool with several commands, a tool other people will use, stored data, settings, startup code, events, or a review of an add-in's structure | references/architecture.md |
| The user is not a programmer, or asks where to put a file or how to run it | references/beginner.md |
| The user cannot install anything, has only a chat assistant, or asks for Dynamo or a macro | references/no-install.md |
| An error message from Revit, pyRevit, Visual Studio or a build | references/errors.md (or run scripts/db_decode.py) |
| Checking code when you cannot run the safety check script | references/safety-check.md |
| Reviewing an existing tool, add-in, script or pull request | references/review.md |
| A window that should look modern or professional, looks old, or is unreadable in Revit's dark theme; colours, spacing, states | references/ux-look.md |
| Judging or improving the UI/UX of a dialog, window, message or ribbon button | references/ux-review.md |
| Deciding whether and how to build a tool, or checking a plan | references/plan-review.md |
| What a finding of the rehearsal means, or a tool the rehearsal cannot finish | references/rehearsal.md |
| A fact that depends on the user's model or Revit year, an assistant connected to Revit (MCP), or running a script in the open model | references/live-model.md |
| Being stuck, a second opinion, or handing the work to someone else | references/verify-and-resume.md |

## 3. Rules that always apply

1. Call the Revit API only from a valid API context: inside `IExternalCommand.Execute`, an `IExternalEventHandler.Execute`, or a Revit event handler. Never from `Task.Run`, a thread, a timer or a modeless window's button handler.
2. One user action equals one entry in Revit's Undo list.
3. Never show or accept Revit internal units (decimal feet). Convert with the document's own unit settings.
4. Never hard-code unit factors such as 304.8.
5. Respect the current selection. If nothing is selected, say what scope will be used before writing.
6. A command that writes ends with a result: how many changed, how many skipped and why. Count a change only after the commit returned `Committed`.
7. Error text names the elements and the next action. Never show a raw exception to the user.
8. Keep target IDs tied to the intended open document and re-fetch elements; do not keep `Element` objects between user actions. Before writing, recheck the approved target and relevant current values.
9. Write code that works in every supported Revit year. Where years differ (element id numbers, theme, data types), put the difference in one compatibility helper and call that everywhere.
10. Do not invent API members, version numbers or facts about the user's setup. Look a Revit member up before using one you are not sure of: `python scripts/db_api.py Viewport.LabelOffset` gives the signature and the years, `db_api.py find label offset` searches. It answers faster than the web, and for every year. For pyRevit members, check the user's version (references/live-model.md) or say so and give a one-line check. A fact you did not read in the project, hear from the user or find in these pages is an assumption: label it.
11. Revit translates the names of its own parameters. Get them by `BuiltInParameter` (C# `get_Parameter(BuiltInParameter.ALL_MODEL_MARK)`, pyRevit `dbcompat.find_param(el, DB.BuiltInParameter.ALL_MODEL_MARK)`), shared parameters by GUID, and use a name only for project parameters. The same applies to categories: `BuiltInCategory`, never a category name.
12. When the tool asks the user to pick in Revit, Esc is a normal answer. Catch `Autodesk.Revit.Exceptions.OperationCanceledException` (not the `System` one) and stop quietly, and do every pick before the transaction starts.

## 4. Check the code before handing it over

Every piece of Revit code you write or review goes through the safety check first. It finds the card faults in a second and does not forget a rule.

- **You can run code:** `python scripts/db_check.py <file or folder>`. It reads `.py`, `.cs`, `.csproj` and Dynamo `.dyn` files. For code that exists only in the chat (pasted, or shown from an online repository), save it to a file first, or pipe it: `python scripts/db_check.py - --lang pyrevit`. Languages: `pyrevit`, `pyrevit-cpython`, `dynamo`, `cs`.
- **Then prove the Revit calls:** `python scripts/db_api.py check <file or folder> --years 2024-2026`. pyRevit code is never compiled, so an invented member shows up only when the user clicks. This follows the type of each variable and compares every call it can follow with the real `RevitAPI.dll` of 2021 to 2027: members, arguments, read-only and write-only properties, imports, years. What it could not trace it counts; check those by reading. For C# it checks the names only; the build does the rest.
- **Then rehearse a pyRevit tool that writes:** `python scripts/db_rehearse.py <script.py>`. It runs the whole script on a small stand-in model with doors in groups, demolished ones, a colleague's elements, an issued sheet and more, and again when Revit refuses the change, when an error comes halfway and when the user backs out of each dialog. It reports what changed, how many Undo entries, and whether the tool told the user the truth. Give the inputs it needs with `--type "Prefix=A-"`, `--param "Fire Zone=1"`, `--view A103`, `--file list.xlsx`. "NOT REHEARSED" means the stand-in lacks that member: read that part yourself. It runs the script, so use it on code you wrote or have read. See references/rehearsal.md when a finding needs explaining.
- **You cannot run code:** read the code against references/safety-check.md yourself, and say the check was done by reading.

Fix every ERROR before the user sees the code; if you are sure one is a false positive, say why in one line. Fix each WARN or say why it is acceptable here. In one line, tell the user what ran. A clean check means none of the known faults was found; it does not mean the tool was run in Revit.

For a review, run the check on the whole folder first. Even when green, trace every affected write entry point through its final document, targets, validation and commit. Use references/review.md for the acceptance cases.

## 5. Start new tools from the starters

Do not write a new pyRevit button or a new C# add-in project from scratch. When you can run code:

`python scripts/db_new_pyrevit.py --out <folder> --button "<Name>" --kind <kind>`

Kinds: the six of the fast path, `read` (one list), `write` (one fixed change), `window` (your own dialog with a preview). Each creates the whole extension with ready parts in `lib/`, one call each, so do not write your own: `dbpick` (searchable tick list), `dbprogress` (progress with Cancel), `dbresult` (changed, skipped and why), `dbjob` (all three with inputs and preview), `dbreport` (checks with tables and links), `dbsheet` (size on paper, free area, rows, placing), `dbxl` and `dbcsv` (Excel and CSV), `dbui` (scope question, remembered values), `dbcompat` (Revit years, units, parameters), `dbtheme` (light and dark). The first lines of each file show its call. Finish with `python scripts/db_finish.py <folder>`. When you cannot run code, copy the files from `assets/pyrevit/`. Special cases there: a window that stays open (`modeless_script.py`, card 1) and an Excel round trip (`csv_export_script.py`, `csv_import_script.py`, references/data-exchange.md).

For a C# add-in:

`python scripts/db_new_csharp.py --out <folder> --name "<Name>" --kind rename|number|report|write|pick|window|all`

It creates one project that builds for Revit 2021 to 2027, with a new AddInId, ribbon buttons with light and dark icons, the command you chose (`all`: every one), the light and dark theme, ready windows (`Screens.cs`: `PickList.Choose`, `Progress.Run`, `Results.Show`), an installer and Visual Studio debug settings. `rename` (views) and `number` (sheets) are complete tools in one call to `Job.cs`, the C# twin of the fast path: use them for any job with many items and one new value each, and change only the printed command (its properties: references/quick-build.md, the C# part). `Job.cs`, `JobWindow.cs` and `Screens.cs` need no reading. Build, install and debug steps: references/debugging.md.

## 6. Finish honestly

State what was actually verified: read only, compiled, unit-tested outside Revit, or run inside Revit (which version). Then give the shortest in-Revit check: setup, action, expected result. Each card has a Verify step to reuse.

## 7. Scope

In depth: the cards, starters and pages above. When the job goes beyond them (family geometry, creating views, dimensions, MEP systems, Revit LT, cloud services), or a page here does not match what Revit does on the user's machine, follow references/scope.md: check the fact in Autodesk's or pyRevit's documentation for the exact version, follow it, and say what changed in one sentence. Each card's Status line says what is proven, per Revit year; references/scope.md explains the labels.
