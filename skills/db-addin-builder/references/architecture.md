# Architecture checks for Revit tools

**Status:** From docs and the author's judgment. Items marked (verify) need confirming for the target Revit year.

Use this when planning a tool with more than one command, when a tool is going to other people, or when reviewing how an existing add-in is put together. General software design advice is out of scope here; these are the structural faults specific to Revit.

## Step 1 - size the tool first

Do not ask a small script to carry a product's structure. Pick the tier, then apply only its checks.

| Tier | What it is | Checks that apply |
|---|---|---|
| Script | One button, one or two people, under about 200 lines | A3 only |
| Team tool | Several commands, used across an office | A1 to A6 |
| Product | Sold, or deployed widely outside the author's team | A1 to A9 |

If unsure, ask one question: "Who else will run this, and on how many machines?"

## A1 - Logic separated from the Revit API

- **Symptom:** nothing can be tested without opening Revit. Every small change needs a full Revit restart (C#). The same rule is copied into three commands.
- **Wrong:** all work inside `IExternalCommand.Execute` or one long `script.py`: collecting, deciding, writing and showing results mixed together.
- **Right:** three parts. *Read* turns Revit elements into plain data (numbers, text, ids). *Decide* is plain code with no Revit types: numbering rules, matching, validation. *Write* applies the decisions in one transaction. In C#, put *Decide* in a project that does not reference RevitAPI.dll. In pyRevit, put it in `lib/` in a module that does not import `pyrevit` or `Autodesk`.
- **Verify:** the *Decide* part runs and is unit-tested on a machine with no Revit installed.

## A2 - Nothing heavy at Revit startup

- **Symptom:** Revit takes noticeably longer to start after the add-in is installed, for every user, every day.
- **Wrong:** `IExternalApplication.OnStartup` reads files, calls a server, checks a licence online, loads large libraries or builds windows.
- **Right:** `OnStartup` creates the ribbon and returns. Everything else loads the first time a command runs. Never show a dialog at startup. In pyRevit, keep `startup.py` and hooks minimal for the same reason. One exception: a docked panel must be registered at startup (card 15, references/docked-panels.md). Register it hidden, build only its controls, and load no model data until it is shown.
- **Verify:** time Revit's start with and without the add-in. The difference should not be noticeable.

## A3 - No documents or elements kept in static state

- **Symptom:** the tool works on the first project, then edits the wrong project, or crashes, after the user opens a second one or closes the first.
- **Wrong:** `static Document Doc;`, a static list of `Element`, a module-level `doc = revit.doc` reused by a modeless window, a cache that is never cleared.
- **Right:** take the document from the command's arguments each run (`commandData.Application.ActiveUIDocument.Document`, or `uiapp.ActiveUIDocument` inside an external event). Store `ElementId`, never `Element`. If a cache is needed, key it by document and clear it when that document closes (`DocumentClosing` event).
- **Verify:** open two projects, run the tool in each in turn, close one, run again. Each run acts on the active project only.

## A4 - A deliberate home for the tool's data

- **Symptom:** data vanishes when the model is shared, users edit values the tool depends on, or a tool update can no longer read what the old version saved.
- **Decide on purpose:**

| Store | Use when | Watch out |
|---|---|---|
| Shared or project parameters | Users should see, schedule and tag the value | Users can change it; plan for that. The parameter must exist in every model. |
| Extensible Storage | The data is the tool's own and should travel inside the model, hidden | Cannot be scheduled. A schema's fields cannot be changed once created: a new layout needs a new schema GUID and a migration step. |
| File beside the model or in a project folder | Large data, or data shared with other software | Breaks when the model is moved or renamed. Decide who owns the file. |
| Per-user settings file | Preferences such as last-used options | Not project data. Never store results here. |

- **Right:** write down which store holds what, add a version number to stored data from day one, and make reading old versions a tested path.
- **Saved element references:** any file or stored record that points at elements keeps `UniqueId`, not `ElementId` numbers. A tool that moves or rewrites many elements on a live project also saves the values it replaced, so the user can restore them after the Undo list is gone (card 2, "Beyond Undo").
- **Verify:** save data with the tool, update the tool, reopen the model: the old data still reads. Open the model on a second machine: the data is there.

## A5 - Settings and logs where the user can write

- **Symptom:** settings do not save for some users, or "Access denied" on first run. When something fails there is nothing to send to the author.
- **Wrong:** writing next to the DLL (Program Files and ProgramData are often read-only), hard-coded `C:\Users\<name>` or drive letters, no log.
- **Right:** per-user settings and a log file under `%AppData%\<Brand>\<Tool>\`. Office-wide defaults in a read-only shared file that per-user settings override. The log records Revit year and build, tool version, the command, counts, and full exception text. The user sees a short message with "details saved to ...".
- **Run record, for a team tool:** each run also writes a small record beside the log: the inputs (selection or scope, counts), the settings used, the engine or runtime, the Revit build and the pyRevit or tool version, and the result counts. With it, a user's bad result can be replayed on a test model instead of guessed at.
- **Validate at the boundary:** values read from the model, a file or a dialog are checked once, where they enter the tool. Invalid ones go to a "rejected" list with the raw value and the reason, and appear in the result; they never reach the *Decide* part (A1).
- **Result codes, words last:** the *Decide* and *Write* parts return structured results (a code per element: placed, skipped-owned-by-other, rejected-invalid-value...). Only the report turns them into the user's language. Tests then check codes, and changing a message cannot break a test.
- **Verify:** run as a standard (non-admin) user. Change a setting, restart Revit: it persists. Force an error: the log has the details and the dialog does not.

## A6 - One codebase for all Revit years

- **Symptom:** a fix made for 2024 never reaches 2025. Four copies of the project drift apart.
- **Wrong:** a copied project per Revit year.
- **Right:** one set of source files, one build per year, differences in a single compatibility file. See references/versions.md and references/version-matrix.md. In pyRevit, one extension with a version helper in `lib/`.
- **Verify:** a one-line change in shared code appears in every year's build without editing more than one file.

## A7 - Third-party libraries that do not clash

- **Symptom:** "Could not load file or assembly ... version ...", or the add-in works alone and fails when another add-in is installed. The error depends on which add-in loaded first.
- **Why:** add-ins traditionally share one loading context inside Revit, so two add-ins shipping different versions of the same library collide, and Revit ships its own copies of some common libraries.
- **Right:** use as few libraries as possible. Prefer what the runtime already provides (for example the built-in JSON support on .NET 8 and later). Check which version Revit itself ships for the target year and match it. From Revit 2026 the manifest can give an add-in its own loading context (`UseRevitContext` set to false under `ManifestSettings`), and Revit 2027 adds settings for sharing assemblies between add-ins; read the SDK sample manifest for the target year before using them. For older years, merging dependencies into the add-in assembly is a common workaround.
- **Verify:** install alongside two or three widely used add-ins and pyRevit, start Revit, run each command.

## A8 - Events and updaters kept narrow

- **Symptom:** after installing the add-in, ordinary editing in Revit feels slower on large models. Or an endless loop of changes.
- **Wrong:** a `DocumentChanged` handler or an `IUpdater` triggered by every element, doing collection or geometry work each time. Trying to modify the model from `DocumentChanged` (it is read-only there).
- **Right:** ask first whether a button the user clicks is enough; it usually is. If automation is required, register an `IUpdater` with the narrowest trigger possible (one category, one parameter or change type), do the minimum inside it, and make sure its own writes cannot re-trigger it. Unregister on shutdown.
- **Verify:** on a large model, move many elements with the add-in on and off. No visible difference. Check the tool cannot trigger itself.

## A9 - A real way to install, update and remove

- **Symptom:** every machine has a different version. Users copy files by hand. An update needs IT on 50 machines.
- **Right:** a version number shown in the tool (tooltip or About). One install method that puts the manifest and the files in the right per-year folders, and one documented way to remove them. A decided update path: a shared deployment folder, an installer rerun, or for pyRevit an extension folder or repository that every machine points to. Buttons that cannot work in the current context are disabled, with the reason in the tooltip (`IExternalCommandAvailability` in C#). The routes, the package and the release checks are in references/release.md.
- **Verify:** install on a clean machine following only the written steps. Update it. Uninstall it. Revit starts cleanly after each.

## Reporting an architecture review

State the tier you assumed and why. For each check that applies: pass, fail or cannot tell from what was supplied, with the evidence (file and line, or the missing artifact). Order findings by what will hurt users first: wrong-document edits (A3) and data loss (A4) before maintainability (A1, A6). Do not recommend restructuring a working Script-tier tool.
