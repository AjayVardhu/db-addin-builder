---
name: db-addin-builder
description: Use for any Autodesk Revit tool or Revit API code - a pyRevit script, button or bundle, a C# add-in, a Dynamo graph, a Revit dialog or form, a .csproj or .addin file - to plan, design, build, fix, review or release it. Makes tools safe inside Revit - one undo step, project units, no modeless crashes, worksharing skips, light and dark windows, correct builds per Revit year. Also when deciding whether a Revit tool is worth building, or checking a plan or an add-in's architecture; when a Revit tool crashes, freezes, is slow or misbehaves, or an error is pasted from Revit, pyRevit, Dynamo, Visual Studio or a build; when reviewing a Revit tool, script, pull request, or a screenshot of its dialog or ribbon, or designing its UI/UX; when a tool reads or writes Excel or CSV; when continuing work on an existing tool or moving a Dynamo graph or old tool to pyRevit, C# or a newer Revit year; and when an architect or BIM coordinator with no coding background wants to build a Revit tool with AI.
---

# db.Addin Builder

Revit code that compiles is often unsafe inside Revit. This skill holds rule cards for the faults general coding knowledge misses, and a route for every stage from idea to release. Apply only the cards that match the task. A clean safety check or a successful build does not prove a tool works in Revit; only a run in Revit does, so always end with the check to run there. For a window that writes while it stays open, and for importing Excel or CSV back into the model, follow the guard list at the top of card 1 and the data exchange page.

## Fast path: a common pyRevit tool

Rename, number, set or copy a value, create from an Excel list, or list what is wrong, in pyRevit: read references/quick-build.md, use its generator and engine, run the safety check, and hand over. **Open nothing else** unless the job goes beyond that page. If the request leaves one thing open that changes the result (the order of numbering, for example), ask that one question; when nobody can answer, take the page's default and say so. The user gets the tool, the install steps, the choices you made and one check for Revit, in a short message.

In every job, open the fewest pages that cover it, one at a time, and do not read files you only call: `lib/` helpers are described where they are named.

## 0. Start where the user is

People arrive at any stage, with anything from a rough idea to a failing tool. Do the stage they asked for. Do not walk them back through earlier stages.

| They bring | They want | Do this |
|---|---|---|
| A problem or idea, no code | To know if and what to build | Get the missing facts first, one question at a time: references/ask-first.md. Then follow references/plan-review.md: the job today, whether Revit or the office already does it, then Build, Narrow or Use what exists, in its report format. |
| A described tool or a written plan, no code | A design, or a check of the plan | Follow references/plan-review.md steps 4 to 6: size, route, one real run from click to result, a second run, what is fixed and what moves, cards, risks, first test, and a probe of any prototype that comes with it. One page with an evidence label on each finding; the full audit only when asked. Use references/ux-defaults.md for the run. |
| A new window, dialog or ribbon layout to design (UI/UX) | A screen that is clear and safe to use | Start from a screen the user already knows: references/ux-patterns.md (which Revit dialog to follow, four ready screens, the words, and how to improve it with users' feedback). Show the screen as text before coding. Apply references/ux-defaults.md (scope shown before writing, preview, units, Revit words, Cancel changes nothing), then score your own draft with the checklist in references/ux-review.md before showing it. For how it looks, in light and dark: references/ux-look.md. |
| A tool for a team or office, or a question about structure | An architecture that will last | Follow references/architecture.md: size the tool first, then only the checks for that size (logic apart from Revit calls, startup, stored data, settings, events, one codebase for all years, install and update). |
| A tool half built, or an existing tool to extend | To continue without breaking what works | Follow the command from its button to every model change. Write down what it does today, keep the choices already made, and change the smallest part that does the job. For a tool other people use, also check its structure, Revit years and install with references/architecture.md. |
| A clear request | Code | Sections 1 to 6 below. |
| Code that fails, or an error message | A fix | Get the full error text, Revit year, engine or runtime, and what was selected. Decode the message first: run `python scripts/db_decode.py -` and paste it, or look it up in references/errors.md. Then find the first point where behavior leaves the intent, match it to a card and change only what the fix needs. |
| Working code | A review | Follow references/review.md: run the safety check on the folder, walk one real job, rank findings by harm to the user and the model, and report in its format with a verdict. Edit the code only if asked. |
| A screenshot or the code of a dialog, window, message or ribbon button | To know if it is good, or to improve it | Follow references/ux-review.md: score the checks you can see, mark the rest Not visible, and give exact before and after changes. Edit the code only if asked. |
| A tool that works: a Dynamo graph, an old script or add-in | To move it to pyRevit or C#, or to a newer Revit year | Follow references/upgrade.md: record what it does now, take an inventory (`python scripts/db_dyn.py graph.dyn` for a Dynamo graph), move it, then compare the result with the record. For a move to Revit 2025, 2026 or 2027, work through that year's table in references/migration.md. |
| A finished tool | To share or release it | Follow references/release.md: the route for who receives it, the package, the question Revit asks on first start, signing, and the checks before a release. references/versions.md for builds and install folders, references/architecture.md A5 to A9. State which Revit years have real evidence. |

Rules for every stage:

- Read what they supplied before asking anything, then ask only what changes the work, as references/ask-first.md says. Never fill a gap silently.
- Keep what already exists: their naming, structure and choices. Do not rewrite working parts that were not asked about.
- If an earlier issue makes a write unsafe (for example it can target the wrong model), explain it and keep the write disabled or read-only until its scope is fixed.
- A small request gets a small answer. Renaming a button does not need a design review.
- **When stuck** (an error you cannot explain, a fix that did not work, a fact you are not sure of, or a problem no card covers): do not guess and do not repeat the same attempt. Follow references/verify-and-resume.md: re-check the exact Revit year and engine against official Autodesk or pyRevit documentation and the project's own files, name the two likeliest causes, run or give the smallest test that tells them apart (references/live-model.md when a look in the model settles it), carry on with the parts that do not depend on the answer, and keep any write to the model switched off until the doubt is settled. Tell the user plainly what is known, what is not, and the next check.
- For a large plan, a handover to another person or assistant, or a second opinion, use the report format in references/verify-and-resume.md so the next one can continue without starting over.

## 1. Establish the target before a plan or code

Do not plan or write a new tool on guessed facts. Find these from the project first (`.csproj` TargetFramework, `.addin`, `bundle.yaml`, the `script.py` first line). Ask for each one still missing the way references/ask-first.md says; it also holds where the user finds each answer and what to suggest.

- Where the code will run: C# add-in, pyRevit, a Dynamo Python node, or a Revit macro. If the user cannot install software, or has no pyRevit and no compiler, read references/no-install.md and use that route.
- Revit versions to support, lowest and highest. For "any version", propose a range (for example 2021 to the newest release), say so, and say which years have no evidence instead of promising they work.
- For pyRevit: the pyRevit version and the Python engine (IronPython 2.7, IronPython 3 or CPython). For C#: the Visual Studio or .NET SDK installed. For Dynamo: the engine shown in the Python node. What each version can run: references/tool-versions.md.
- Window type: none, modal dialog, floating window (stays open while the user works in Revit), or docked panel (lives in Revit's frame like Properties, open all day across models). When unsure, suggest the modal dialog.
- Does the command write to the model, to roughly how many elements, and in which scope (selection, active view, whole model)?
- Who is asking: a developer, or someone who knows Revit but not code? For the second, read references/beginner.md before answering and follow it throughout.

Then write the target line from references/ask-first.md: what is known, and every assumption marked "assumed". If the user is not there to answer, use the suggested answer, mark it assumed, and keep writes to the selection until it is confirmed. A fix, a review or a one-line change does not need these questions: ask only for the fact that job depends on.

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
| Rename, number, set or copy a parameter, create from an Excel list, or a report, in pyRevit | references/quick-build.md (alone) |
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
10. Do not invent API members, version numbers or facts about the user's setup. If unsure a member exists in the target Revit or pyRevit version, check it in the user's Revit (references/live-model.md) or say so and give the user a one-line check. A fact you did not read in the project, hear from the user or find in these pages is an assumption: label it.
11. Revit translates the names of its own parameters. Get them by `BuiltInParameter` (C# `get_Parameter(BuiltInParameter.ALL_MODEL_MARK)`, pyRevit `dbcompat.find_param(el, DB.BuiltInParameter.ALL_MODEL_MARK)`), shared parameters by GUID, and use a name only for project parameters. The same applies to categories: `BuiltInCategory`, never a category name.
12. When the tool asks the user to pick in Revit, Esc is a normal answer. Catch `Autodesk.Revit.Exceptions.OperationCanceledException` (not the `System` one) and stop quietly, and do every pick before the transaction starts.

## 4. Check the code before handing it over

Every piece of Revit code you write or review goes through the safety check first. It finds the card faults in a second and does not forget a rule.

- **You can run code:** `python scripts/db_check.py <file or folder>`. It reads `.py`, `.cs`, `.csproj` and Dynamo `.dyn` files. For code that exists only in the chat (pasted, or shown from an online repository), save it to a file first, or pipe it: `python scripts/db_check.py - --lang pyrevit`. Languages: `pyrevit`, `pyrevit-cpython`, `dynamo`, `cs`.
- **You cannot run code:** read the code against references/safety-check.md yourself, and say the check was done by reading.

Fix every ERROR before the user sees the code; if you are sure one is a false positive, say why in one line. Fix each WARN or say why it is acceptable here. In one line, tell the user what ran. A clean check means none of the known faults was found; it does not mean the tool was run in Revit.

For a review, run the check on the whole folder first. Even when green, trace every affected write entry point through its final document, targets, validation and commit. Use references/review.md for the acceptance cases.

## 5. Start new tools from the starters

Do not write a new pyRevit button or a new C# add-in project from scratch. When you can run code:

`python scripts/db_new_pyrevit.py --out <folder> --button "<Name>" --kind job|read|write|window`

Kinds: `job` (many items, one new value each: references/quick-build.md), `read` (a report), `write` (one fixed change), `window` (your own dialog with a preview). It creates the whole extension: a script that follows the cards, `bundle.yaml`, icons, and `lib/` with ready parts, one call each, so do not write your own: `dbpick` (searchable tick list), `dbprogress` (progress with Cancel), `dbresult` (what changed and what was skipped), `dbjob` (the three together with inputs and preview), `dbxl` and `dbcsv` (Excel and CSV lists), `dbui` (scope question, remembered values), `dbcompat` (Revit years, units, parameters), `dbtheme` (light and dark). The top of each file shows its call. Then edit `script.py`. When you cannot run code, copy the files from `assets/pyrevit/`. Two more buttons for special cases are there too: a window that stays open (`modeless_script.py`, card 1) and an Excel round trip (`csv_export_script.py`, `csv_import_script.py`, references/data-exchange.md).

For a C# add-in:

`python scripts/db_new_csharp.py --out <folder> --name "<Name>"`

It creates one project that builds for Revit 2021 to 2027, with a new AddInId, ribbon buttons with light and dark icons, four commands that follow the cards (read only, write, pick, a window that stays open), a light and dark window theme, the same three ready windows (`Screens.cs`: `PickList.Choose`, `Progress.Run`, `Results.Show`), an installer and Visual Studio debug settings. Then edit `WriteCommand.cs` or `ReportCommand.cs` for the user's job. Build, install and debug steps: references/debugging.md.

## 6. Finish honestly

State what was actually verified: read only, compiled, unit-tested outside Revit, or run inside Revit (which version). Then give the shortest in-Revit check: setup, action, expected result. Each card has a Verify step to reuse.

## 7. Scope, and what to do beyond it

The read starter and cards 2 and 3 were run in Revit 2024 with pyRevit 6.5 and IronPython 2.7. The C# is compiled against the Revit 2021 to 2027 API, and the rest is checked against Autodesk's documentation and the pyRevit source. Each card's Status line says which applies. Revit, pyRevit and Dynamo keep changing, and the user's setup can be newer or different. Checking and adapting is your part of the work.

- **In depth:** the cards, starters and pages routed above.
- **Lighter here:** building geometry in the family editor, creating views, view templates and graphics, dimensions, MEP systems and structural analysis, Revit LT, Autodesk Platform Services, Rhino.Inside.Revit. For these, work from Autodesk's documentation for the target year and keep the rules of section 3.
- **Member signatures:** Autodesk's API documentation for the target year is the reference.
- **Tool versions:** references/tool-versions.md.

When the task or the user's setup goes beyond these pages, or something here does not match what Revit does on their machine:

1. Check the fact in official Autodesk or pyRevit documentation, or the pyRevit source, for the exact version. Do not answer it from memory.
2. Where the documentation or the user's Revit differs from a page here, follow the documentation and what Revit shows. Correct the code and continue.
3. Tell the user what you changed and why, in one sentence, as a fact about their version ("In pyRevit 7 this call is X, so the script uses X"). No apology and no commentary on the skill or on earlier answers: differences between versions are normal, and handling them is the job. If the user asks where the difference came from, answer plainly.
4. Keep the always-on rules of section 3. They hold in every version.
5. Build the careful version first: read-only, then a write limited to the selection, on a copy of the model.
6. Give the check to run in Revit and say what to send back. A correction worth keeping can be sent as an issue on the skill's repository.

## Card status labels

Each card carries a status, per Revit year where known. `Ran in Revit <years>` means someone ran the Verify step in those years. `Compiles <years>` means the C# compiled against those years' API, which proves members exist and nothing about behavior. `From docs` means it follows Autodesk or pyRevit documentation only. `Untested` means the pattern is drafted only. When the user's Revit year has no `Ran in Revit` evidence for a card you rely on, say so in one line and give the Verify step.

## Working with other skills

This skill covers runtime safety. If the host exposes a Revit API reference skill (for exact member signatures) or a pyRevit extension-authoring skill (for bundle packaging), use it for that question and keep these rules for behavior inside Revit. When advice conflicts, prefer whichever is verified for the target Revit version.
