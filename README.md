<p align="center">
  <img src="assets/brand/logo.png" alt="" width="96" height="96">
</p>

<h1 align="center">db.Addin Builder</h1>

<p align="center">
  <b>The Revit rules your AI assistant does not know.<br>Plan, build, check and fix Revit tools with any AI assistant, from idea to release.</b>
</p>

<p align="center">
  <a href="#install">Install</a> ·
  <a href="#quickstart">Quickstart</a> ·
  <a href="#choose-your-stage">Choose your stage</a> ·
  <a href="#honest-status">Honest status</a> ·
  <a href="CONTRIBUTING.md">Contribute</a>
</p>

<p align="center">
  <a href="https://github.com/AjayVardhu/db-addin-builder/actions/workflows/checks.yml"><img src="https://github.com/AjayVardhu/db-addin-builder/actions/workflows/checks.yml/badge.svg" alt="Checks"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="MIT license"></a>
  <a href="#honest-status"><img src="https://img.shields.io/badge/C%23%20compile%20coverage-Revit%202021%E2%80%932027-FFB800.svg" alt="C# compile coverage: Revit 2021 to 2027"></a>
  <img src="https://img.shields.io/badge/version-0.7-12161D.svg" alt="Version 0.7">
</p>

db.Addin Builder is an open-source skill that teaches an AI assistant how Autodesk® Revit® behaves, so the tool it writes for you follows Revit's rules and not only the compiler's: it does not crash Revit, undoes in one step, speaks the project's units and reports exactly what changed. It is for anyone who builds Revit tools with AI: architects, engineers and BIM coordinators writing their first script, BIM managers and computational designers automating their office, and developers who ship add-ins to whole offices. It works in **C#, pyRevit and Dynamo**, for **Revit 2021 to 2027**, on **new tools, half-built tools and tools that already exist**.

- **15 rule cards** for what breaks inside Revit: one-step Undo, project units, floating windows and docked panels, workshared and cloud models, warning dialogs, progress and Cancel, picking, speed, model traps such as links, groups and design options, and the everyday BIM jobs of families, shared parameters and IFC export.
- **It asks before it builds.** One question at a time, it tells you where in Revit to find the answer, and it suggests one when you do not know. No guessed Revit year, no guessed scope.
- **Starters that are ready to run:** pyRevit buttons that read, write and open a dialog, and a C# add-in that builds for seven Revit years from one project.
- **Scripts that check the work:** a safety checker for Revit code, a decoder for Revit error messages, and an inventory for Dynamo graphs.
- **Version knowledge with sources:** which pyRevit release, Python engine, Dynamo and Visual Studio go with which Revit year.
- **Evidence, card by card:** what ran in Revit, what compiles, and what comes from Autodesk's documentation.

> **First try:** use the read-only example on a copy of a model. It changes nothing. The status of every card is in [Honest status](#honest-status).

## The problem

Ask an AI for a Revit tool and the code usually compiles. Then, inside Revit:

- the floating window crashes Revit when you click Apply
- Ctrl+Z undoes 1 of 200 changes
- you type 100 mm and the wall moves 30 metres
- fifty warning dialogs appear in a row
- on a workshared model, half the elements are silently missed
- on a big model Revit shows "Not Responding" and the user ends the process
- it loads in Revit 2024 and fails in 2025

### Even if you write add-ins for a living

You would catch the obvious faults yourself. These are the quiet ones, which pass review, compile, and show up weeks later in someone else's model:

- pyRevit's `with revit.Transaction(...)` does not tell your script when Revit refused the commit, in every release up to 7.1.0. The tool reports "13 changed" and nothing changed.
- Your Esc handler catches `System.OperationCanceledException`. Revit throws its own type, so a user pressing Esc during a pick gets an error dialog.
- `GetCheckoutStatus` said the element was free, but it reads the local copy. Another user borrowed it a minute ago, and the write fails half way through.
- The CSV export records `doc.PathName` to match the file later. On a workshared model every user's local copy has its own path, so a colleague's file is refused.
- The family reload overwrites the type values the project team set, because `IFamilyLoadOptions` was told to.
- The tool points Revit at its own shared parameter file and never puts the user's back.
- IFC export throws "no open transaction", while PDF and DWG export never needed one.
- The docked panel is registered in a ribbon command: it works once, then "already registered".
- `IntegerValue` is removed in 2026, `BuiltInParameterGroup` in 2025, and Revit 2027 ignores manifests in ProgramData. The add-in simply disappears from the ribbon.

Each of these is a rule card with the symptom, the code an assistant usually writes, the right pattern in C# and pyRevit, its source in Autodesk's or pyRevit's documentation, and a check to run in Revit.

### What a developer gets out of it

- **A reviewer that knows Revit.** `db_check.py` finds these faults in `.cs`, `.py`, `.csproj` and Dynamo files, and runs as a GitHub Action on every pull request or as a pre-commit hook before every commit.
- **One project for seven Revit years.** The C# starter builds for 2021 to 2027 (.NET Framework 4.8, .NET 8 and .NET 10) from one `.csproj`, and a reusable workflow builds it in CI with no Revit installed.
- **Every card's C# compiled against seven API years** on every push, so a member that does not exist in a year shows up before a user meets it.
- **An error decoder** for the messages Revit, pyRevit and Visual Studio actually print: cause, fix, card and source.
- **An assistant that asks before it builds**: which Revit years, which pyRevit and engine, which scope, which window. No guessed versions.

These are not coding mistakes. They are Revit rules a general assistant does not apply unless it is told. This skill tells it, checks its work with scripts, and makes it say what was really tested.

## Install

The skill is the folder [`skills/db-addin-builder`](skills/db-addin-builder/). Copy the **whole folder**, not only `SKILL.md`.

### Claude Code

```sh
git clone https://github.com/AjayVardhu/db-addin-builder
mkdir -p "$HOME/.claude/skills"
cp -R db-addin-builder/skills/db-addin-builder "$HOME/.claude/skills/"
```

For one project only, copy it into `<project>/.claude/skills/` instead.

### Codex

```sh
git clone https://github.com/AjayVardhu/db-addin-builder
mkdir -p "$HOME/.agents/skills"
cp -R db-addin-builder/skills/db-addin-builder "$HOME/.agents/skills/"
```

For a Windows PowerShell first install (after cloning):

```powershell
$skills = Join-Path $HOME '.agents\skills'
New-Item -ItemType Directory -Force -Path $skills | Out-Null
Copy-Item -Recurse '.\db-addin-builder\skills\db-addin-builder' -Destination $skills
```

For a single project, copy the folder into `<project>/.agents/skills/` instead. In Codex CLI or the IDE extension, use `/skills` and select `db-addin-builder` to confirm discovery. If it does not appear, restart Codex. See [OpenAI’s skill discovery guide](https://learn.chatgpt.com/docs/build-skills#where-codex-loads-local-skills).

### Cursor and other Agent Skills tools

Copy the same folder into `~/.cursor/skills/`, or `<project>/.agents/skills/` for other tools that read Agent Skills. Confirm the folder in your tool's documentation.

### Chat only: Copilot, ChatGPT, Claude.ai, Gemini

Download and attach [`dist/db-addin-builder-all-in-one.md`](dist/db-addin-builder-all-in-one.md) to a new chat, then say: “Follow the attached db.Addin Builder guide for this Revit task.” If uploads are unavailable, paste the body of [`PROMPT.md`](PROMPT.md) as the first message. This uses the guidance in that chat, not an installed skill, and does not require changing ChatGPT’s account-wide Custom Instructions.

For a dedicated Microsoft 365 Copilot agent or a no-install Dynamo workflow, see [COPILOT.md](COPILOT.md).

## Quickstart

### Review or fix a tool you already have

🔍 **Review** - point the assistant at your script or add-in folder:

> Review this pyRevit tool before we roll it out to the office.

It runs the safety check, follows one real job from click to result, and gives findings ranked by harm with the line, the fix and a check in Revit, then a verdict.

🩺 **Fix** - paste the error exactly as Revit shows it:

> My tool shows "Starting a transaction from an external application running outside of API context is not allowed". Revit 2024, pyRevit.

It decodes the message, names the cause, changes only what the fix needs and tells you how to confirm it in Revit.

### Build your first tool, no coding needed

💡 **1. Idea** - say what you do by hand today:

> I'm an architect and have never coded. Every week I check which doors have no Mark. Is a tool worth it?

It checks whether a schedule or a filter already does the job, then says Build, Narrow or Use what exists.

🧭 **2. Plan** - if it says Build:

> Plan it as a read-only pyRevit button for Revit 2024.

You get one run from click to result, the risks and the first test.

🛠️ **3. Build** - ask for the code:

> Build it.

It starts from the pyRevit starter, which already follows the cards, runs the safety check and gives you whole files with exact folder paths.

✅ **4. Test** - run it in Revit on a test model and paste back what you see. Read-only first, then the version that writes.

### For developers

🧱 **Add to an add-in you ship** - name the years and the shape:

> Add a docked panel to our C# add-in that lists unplaced rooms and selects them on click. It ships for Revit 2024 to 2026.

It asks what it cannot read from your `.csproj` and `.addin`, registers the panel at startup, keeps every model change behind an external event, and checks the members exist in each year.

🚦 **Guard your pull requests** - let the checker review every change:

> Add the db-check GitHub Action to this repository and fix what it finds.

It adds the Action pinned to a release, runs the check, and fixes the findings with the card each one comes from.

## How it works

| Part | What it holds | What it does |
|---|---|---|
| **Rule cards** | 15 cards, each with the symptom, the wrong code AI usually writes, the right pattern in C# and pyRevit, and a check in Revit | Stops the faults that compile but fail inside Revit |
| **Stage guides** | Plan review, common jobs with a tool brief, architecture, UI/UX patterns, UI/UX defaults, UI/UX review, code review, upgrade, data exchange, debugging, beginner mode, no-install route | Starts the work at the stage you bring |
| **Scripts** | Safety check, error decoder, Dynamo inspector, pyRevit and C# project generators | Checks and builds, so nothing relies on memory |
| **Evidence log** | Ran in Revit, Compiles, Tested outside Revit, From docs, per card and per Revit year | Tells you what has really been tested |

**When the assistant gets stuck**, the skill tells it what to do instead of guessing: check the fact for your exact Revit year in Autodesk's or pyRevit's documentation, name the two likeliest causes, run or give you the smallest test that tells them apart, carry on with the parts that are safe, and keep any write to your model switched off until the doubt is settled. It then writes a status note so you, another assistant or a new chat can continue where it stopped ([verify-and-resume.md](skills/db-addin-builder/references/verify-and-resume.md)).

## Choose your stage

You never have to follow every stage. Start wherever you are; the skill does that stage and does not make you repeat earlier ones.

| Stage | Use it to... |
|---|---|
| ❓ [**Ask first**](skills/db-addin-builder/references/ask-first.md) | Before planning or building, the assistant asks for the facts it would otherwise guess, one question at a time, tells you where in Revit to find the answer, and suggests one when you do not know |
| 💡 [**Idea**](skills/db-addin-builder/references/plan-review.md) | Decide whether a tool is worth building, or whether Revit or your office already does the job |
| 🧰 [**Common jobs**](skills/db-addin-builder/references/recipes.md) | Start from the nearest of 13 everyday jobs (renumber, set a parameter, sheets from a list, batch export...), with a one-message tool brief and the trap particular to each; examples for architecture, structure and MEP |
| 🧭 [**Plan**](skills/db-addin-builder/references/plan-review.md) | Choose pyRevit, C#, Dynamo or a no-install route; one run from click to result; the risks and the first test |
| 🏗️ [**Architecture**](skills/db-addin-builder/references/architecture.md) | Structure a team tool or product: logic apart from Revit calls, startup, data, settings, events, one codebase for every Revit year |
| 🎨 [**UI/UX design**](skills/db-addin-builder/references/ux-patterns.md) | Choose a dialog, a floating window or a docked panel like Properties ([card 15](skills/db-addin-builder/references/docked-panels.md)), and design it from a screen your users already know in Revit, start from a ready dialog with a preview, then improve it with their feedback ([rules](skills/db-addin-builder/references/ux-defaults.md)) |
| 🖼️ [**UI/UX review**](skills/db-addin-builder/references/ux-review.md) | Score a screenshot or XAML against 20 checks and get exact before-and-after changes |
| 🛠️ [**Build**](skills/db-addin-builder/SKILL.md) | Get code from starters that already follow the cards, checked by the safety script before you see it |
| 🧩 [**Continue**](skills/db-addin-builder/SKILL.md#0-start-where-the-user-is) | Extend a half-built or existing tool without breaking what already works |
| 🩺 [**Debug**](skills/db-addin-builder/references/errors.md) | Decode an error from Revit, pyRevit, Visual Studio or a build: cause, fix and a check |
| 🔍 [**Review**](skills/db-addin-builder/references/review.md) | Rank findings by harm to the user and the model, with a clear verdict |
| 📊 [**Excel and CSV**](skills/db-addin-builder/references/data-exchange.md) | Export a list, edit it in Excel and bring it back safely |
| 🔁 [**Upgrade**](skills/db-addin-builder/references/upgrade.md) | Move a Dynamo graph to pyRevit or C#, or a tool to a newer Revit year |
| 🚀 [**Release**](skills/db-addin-builder/references/versions.md) | Build for each Revit year, install for an office, and state which years have evidence |
| 🧩 [**Tool versions**](skills/db-addin-builder/references/tool-versions.md) | Which pyRevit release, Python engine, Dynamo and Visual Studio go with which Revit year, each row with its source, and what to do when yours is not listed |
| 🧱 [**Stuck**](skills/db-addin-builder/references/verify-and-resume.md) | Cross-check, test the likeliest causes, continue the safe parts and hand over cleanly |

## Rule cards

Each card has the symptom, the wrong code AI usually writes, the right pattern in C# and pyRevit, and a short check to run in Revit.

| Card | Fixes |
|---|---|
| 1 Threading | Modeless windows and the API context (ExternalEvent) |
| 2 Transactions | One action, one undo |
| 3 Units | Project units instead of internal feet |
| 4 Failures | Warning dialogs during batch writes |
| 5 Worksharing | Elements owned by other users, with a skip report; cloud models (Autodesk Docs, BIM 360) and one model name for every user's local copy |
| 6 Progress | Progress and Cancel on long runs |
| 7 Versions | .NET 4.8, .NET 8, .NET 10, 64-bit ElementId, and a per-year change matrix |
| 8 pyRevit | IronPython vs CPython, real `forms` functions, bundle layout |
| 9 Picking | Esc during a pick is an answer, not an error |
| 10 Speed | Filtered collectors, no model search or `Regenerate` inside a loop |
| 11 Model traps | Why "all doors" is not what the user means: linked models, groups, design options, phases, pinned elements, nested families, type parameters |
| 12 Families | Load, reload, place and edit families: project values kept on reload, types activated before placing, no family edit inside a transaction |
| 13 Shared parameters | Add and find parameters by GUID, bind to more categories without losing the old ones, leave the user's shared parameter file setting alone |
| 14 IFC export | The transaction IFC export needs, rolled back afterwards; one 3D view; the office's saved IFC setup passed by name |
| 15 Docked panels | A panel in Revit's frame like Properties: registered once at startup with a fixed id, follows the active model, writes through an external event; C# and pyRevit (`forms.WPFPanel`) |

Plus pages for common jobs, UI/UX patterns, architecture, UI/UX defaults, UI/UX review, plan review, code review, Excel/CSV exchange, upgrading, debugging a C# add-in, a no-install route through Dynamo, and a beginner mode for architects and BIM coordinators who have never coded.

## Tools the assistant runs

Rules alone depend on the assistant remembering them. These scripts do not.

| Tool | What it does |
|---|---|
| `db_check.py` | Scans `.py`, `.cs`, `.csproj` and Dynamo `.dyn` files for the card faults: transactions in loops, hard-coded units, API calls from other threads, invented `pyrevit.forms` functions, Python 3 syntax in IronPython and more. The assistant runs it on its own code before you see it. |
| `db_decode.py` | Paste an error from Revit, pyRevit, Visual Studio or a build; get the likely cause, the fix, the card, a check and a source. 33 messages. |
| `db_dyn.py` | Lists what is inside a Dynamo graph before it is moved: version, run mode, inputs, Python nodes and their engine, Revit nodes, packages it needs. |
| `db_new_pyrevit.py` | Creates a complete pyRevit button that already follows the cards: selection scope, one undo step, worksharing skips, result report, light and dark icons. |
| `db_new_csharp.py` | Creates one C# project that builds for Revit 2021 to 2027, with ribbon icons, four example commands, an installer and Visual Studio debug settings. |

All five use Python's standard library only and are covered by tests. You can run them without an assistant:

```sh
python skills/db-addin-builder/scripts/db_check.py path/to/your/extension
python skills/db-addin-builder/scripts/db_decode.py error.txt
python skills/db-addin-builder/scripts/db_dyn.py path/to/graph.dyn
```

**For developers.** The safety check also runs as a GitHub Action (`uses: AjayVardhu/db-addin-builder@v0.7.0`, findings shown as annotations) and as a [pre-commit](https://pre-commit.com) hook (`id: db-check`); both skip files with no Revit code. A [reusable workflow](.github/workflows/revit-build.yml) builds an add-in for every Revit year without Revit installed. `pip install git+https://github.com/AjayVardhu/db-addin-builder` gives `db-check`, `db-decode` and `db-dyn`. Keep a release tag (as above) or a commit id in pipelines, so an update reaches them only when you choose.

## Honest status

Every card carries evidence per Revit year, and a level is never rounded up:

- **Ran in Revit** - someone ran it in that Revit year and saw the result.
- **Compiles** - the C# built against that year's Revit API. This proves the API members exist, not that the tool behaves.
- **Tested outside Revit** - helpers with no Revit in them, run in the same engines Revit uses.
- **From docs** - written from Autodesk or pyRevit documentation only.

| Evidence | What it covers today |
|---|---|
| **Ran in Revit** | Revit 2024.3, pyRevit 6.5.4, IronPython 2.7.12 (28 Nov 2026): the read-only starter (doors with no Mark); card 2, 13 doors changed as one Undo entry; card 3, typed lengths read correctly in metric and imperial projects. |
| **Compiles** | The C# of cards 1 to 7 and 9 to 15, the API members named on the common jobs page, the data exchange page and the generated C# starter, for every year 2021 to 2027, on every push. The starter's installer also runs on GitHub's Windows machines. |
| **Tested outside Revit** | The pyRevit starters and helpers parse, and the interface and environment helpers run, in IronPython 2.7.12, IronPython 3.4.2, CPython 3.8 and CPython 3.12 on every push; the CSV helpers in IronPython 2.7.12 and CPython 3, the CSV helper also in .NET Framework 4.8 and .NET 8; the dialog's XAML loaded by WPF; the dialog starter's logic with Revit replaced by stand-ins; all five scripts; the modeless test window's and the docked panel's logic with Revit replaced by stand-ins; the docked panel's XAML loaded by WPF. |

**Next to be run in Revit.** These are built, compile or pass their tests outside Revit, and have a written Revit test ready. Results are added to [TESTING.md](TESTING.md) as each one runs:

- the C# starter loading in Revit at all, and its four commands
- card 1, the window that stays open (pyRevit and C#), including switching models while it is open
- card 9, Esc during a pick, and the exact message Revit shows
- the Excel/CSV round trip through a real Excel
- the read and write starters after their last changes (they passed before them; a rerun is due), including the new question they ask when nothing is selected
- the dialog starter (`--kind window`): how it opens, previews and looks in Revit's light and dark theme
- card 4 warnings, card 5 worksharing skips, card 6 progress and Cancel, card 10 timings
- card 11 model traps (groups, design options, phases, pinned, nested, links), written from Autodesk's documentation
- cards 12 to 14: families, shared parameters and IFC export, written from Autodesk's documentation
- card 15, the docked panel (pyRevit test T4p is written and its button is in the test download)
- light and dark ribbon icons switching with Revit's theme
- every Revit year other than 2024

The next test session in Revit 2024 is written out step by step in [revit-tests/TEST-SESSION.md](revit-tests/TEST-SESSION.md). Results go into [TESTING.md](TESTING.md) and this table, with the date and Revit build.

## Check it yourself

Don't take this README's word for it. [benchmark/independent-review.md](benchmark/independent-review.md) describes a fair comparison anyone, person or AI, can repeat: the same prompts with and without the skill, on the same model, answers scored blind against written criteria. Report where the skill helps, where it makes no difference, and where it makes an answer worse. All three are useful. On ten requests where the obvious answer fails inside Revit ([task set v0.2](benchmark/tasks-v0.2.md)), Claude Sonnet 5.5 with the skill passed the static check on 10 of 10 and without it on 4 of 10: [results, answers and how to read them](benchmark/results/2026-12-01-claude-sonnet-5.5/README.md).

## Learn more

- [SKILL.md](skills/db-addin-builder/SKILL.md): what the assistant reads, start to finish.
- [ARCHITECTURE.md](ARCHITECTURE.md): how the skill, cards, scripts, tests and benchmarks fit together, and which files are generated.
- [TESTING.md](TESTING.md): the evidence log, per card and per Revit year.
- [revit-tests/TEST-SESSION.md](revit-tests/TEST-SESSION.md): the next tests in Revit, step by step.
- [benchmark/independent-review.md](benchmark/independent-review.md): how to compare answers with and without the skill.
- [CHANGELOG.md](CHANGELOG.md): what changed and when.

## Security and privacy

- **The scripts are local.** `db_check.py`, `db_decode.py` and `db_dyn.py` only read the files you name and print a report. The two generators write only into the folder you give them. No packages, no network calls, no telemetry. They are short; read them.
- **The skill itself is text.** It guides an assistant; it runs nothing inside Revit. As with any code, try a new tool on a test model before using it on a live project.
- **What you paste into an AI is your responsibility.** No client names, model files or contract details; follow your company's AI policy. See [SECURITY.md](SECURITY.md) to report a problem.

## Contribute

The author runs Revit 2024. **Revit testers are wanted for 2025, 2026 and 2027**, and for 2021 to 2023. Pick one card, run its Verify step on a copy of a model (most take 5 minutes) and send the result with the [card test form](https://github.com/AjayVardhu/db-addin-builder/issues/new?template=card_test.yml). Pass or fail, each result goes into [TESTING.md](TESTING.md) under your name or handle, so the evidence for every year comes from more than one person. See [CONTRIBUTING.md](CONTRIBUTING.md). Report symptoms users actually hit with the exact Revit build; never attach client models or company files.

## Roadmap

| Release | What it brings |
|---|---|
| **0.7** (now) | 15 rule cards, the safety check with families, shared parameter, IFC and docked panel rules, 33 decoded error messages, the v0.2 benchmark, every C# card compiled for 2021 to 2027 |
| **0.8** | The written Revit 2024 test session run and recorded: C# starter, cards 1, 9 and 11 to 15, the Excel/CSV round trip. Migration notes for 2025 to 2027. Test buttons for cards 11 to 14 |
| **1.0** | Every card Ran in Revit 2024, each card confirmed in at least one other Revit year by an outside tester, a published release for every version, and the cards as a browsable documentation site |

See the [changelog](CHANGELOG.md).

## License and scope

[MIT](LICENSE). Use, change and share it, including commercially, keeping the copyright notice.

Built from public Autodesk and pyRevit documentation and the author's own experience. It contains no employer or client standards, templates or project data.

db.Addin Builder is an independent project. It is not affiliated with, sponsored by or endorsed by Autodesk, Inc. Autodesk and Revit are registered trademarks or trademarks of Autodesk, Inc., and/or its subsidiaries and/or affiliates in the USA and/or other countries.
