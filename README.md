<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/brand/lockup-dark.png">
    <img src="assets/brand/lockup-light.png" alt="db. Addin Builder" width="274" height="88">
  </picture>
</p>

<p align="center">
  <b>The Revit rules your AI assistant does not know.<br>Plan, build, check and fix Revit tools with any AI assistant, from idea to release.</b>
</p>

<p align="center">
  <a href="#install">Install</a> ·
  <a href="#quickstart">Quickstart</a> ·
  <a href="#rule-cards">Rule cards</a> ·
  <a href="#honest-status">Honest status</a> ·
  <a href="CONTRIBUTING.md">Contribute</a>
</p>

<p align="center">
  <a href="https://github.com/AjayVardhu/db-addin-builder/actions/workflows/checks.yml"><img src="https://github.com/AjayVardhu/db-addin-builder/actions/workflows/checks.yml/badge.svg" alt="Checks"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="MIT license"></a>
  <a href="#honest-status"><img src="https://img.shields.io/badge/C%23%20compile%20coverage-Revit%202021%E2%80%932027-2FA898.svg" alt="C# compile coverage: Revit 2021 to 2027"></a>
  <img src="https://img.shields.io/badge/version-0.10.0-1F3D34.svg" alt="Version 0.10.0">
</p>

db.Addin Builder is an open-source skill that teaches an AI assistant how Autodesk® Revit® behaves, so the tool it writes follows Revit's rules and not only the compiler's. It is for anyone who builds Revit tools with AI: architects, engineers and BIM coordinators writing their first script, BIM managers and computational designers automating their office, and developers who ship add-ins to whole offices. **C#, pyRevit and Dynamo · Revit 2021 to 2027 · new, half-built or existing tools.**

- **It rehearses the tool before you open Revit.** The whole script runs on a small stand-in model full of traps: a colleague's elements, doors in groups, a refused change, an error halfway, Cancel in every dialog. It is strongest on parameters, names, views and sheets, and says so when a tool needs something it cannot play. A tool that says "12 doors numbered" when Revit kept none is caught here, not in your project.
- **It proves the Revit calls.** pyRevit code is never compiled, so an invented member shows up only when you click. The skill follows each variable through the script and compares every call whose type it can follow with the real Revit API of seven years; the rest it counts. On 689 public pyRevit files it found 12 calls that cannot work, confirmed by reading the code, not in Revit.
- **16 rule cards** for what breaks inside Revit, from one-step Undo and project units to docked panels, workshared models, families, IFC and views on sheets.
- **It asks before it builds**, one question at a time, and suggests an answer when you do not know.
- **It does not start from an empty file.** For common jobs the assistant starts from code that is tested on every push, in pyRevit and C#, and changes only what you asked for, so there is less to write and less to go wrong.
- **A preview before anything changes**, Cancel, one Undo, and a reason for every element that was skipped, in windows that follow Revit's light and dark theme.
- **Ready for AI in the live model**: when to use Autodesk's or pyRevit's MCP server to check a fact in your open model, and how to do it safely.
- **Scripts that check the work**: a safety check for Revit code, an error decoder and a Dynamo graph inventory.
- **Evidence card by card**: what ran in Revit, what compiles, what comes from Autodesk's documentation.

> **First try:** use the read-only example on a copy of a model. It changes nothing.

<p align="center">
  <img src="assets/ui/job-light-dark.png" alt="The rename tool in Revit's light and dark theme: find, replace with, prefix, a list of every view with its name now and after, and a button that says Rename 24 views" width="860">
</p>
<p align="center"><sub>The rename tool the skill starts from. Drawn by Windows from the starter's own files, with sample data.</sub></p>

## The problem

Ask an AI for a Revit tool and the code usually compiles. Then, inside Revit:

- the floating window crashes Revit when you click Apply
- Ctrl+Z undoes 1 of 200 changes
- you type 100 mm and the wall moves 30 metres
- fifty warning dialogs appear in a row
- on a workshared model, half the elements are silently missed
- it loads in Revit 2024 and fails in 2025

**Even if you write add-ins for a living**, the quiet ones pass review and show up weeks later:

- pyRevit's `with revit.Transaction(...)` does not report a refused commit (7.2.0 adds a value you must read yourself), so the tool says "13 changed" and nothing changed.
- Revit's Esc during a pick is not `System.OperationCanceledException`, so the user gets an error dialog.
- A family reload overwrites the project team's type values; IFC export throws "no open transaction".
- A docked panel registered from a ribbon command works once, then "already registered".
- `IntegerValue` is gone in 2026, `BuiltInParameterGroup` in 2025, and Revit 2027 ignores manifests in ProgramData.

Each one is a rule card: the symptom, the code an assistant usually writes, the right pattern in C# and pyRevit, the source, and a check to run in Revit.

## Install

It is a skill: a folder of rules, starters and checks that your assistant reads. Nothing is installed in Revit.

**Claude.ai and the Claude app:** download [`db-addin-builder-skill.zip`](https://github.com/AjayVardhu/db-addin-builder/raw/main/dist/db-addin-builder-skill.zip) and upload it as a skill in the settings. Do not unzip it.

**Claude Code:** put the skill in your skills folder. Run the same lines again to update it.

Windows (PowerShell):

```powershell
$zip = Join-Path $env:TEMP 'db-addin-builder-skill.zip'
Invoke-WebRequest https://github.com/AjayVardhu/db-addin-builder/raw/main/dist/db-addin-builder-skill.zip -OutFile $zip
Expand-Archive $zip (Join-Path $HOME '.claude\skills') -Force
```

Mac or Linux:

```sh
curl -L -o /tmp/db-skill.zip https://github.com/AjayVardhu/db-addin-builder/raw/main/dist/db-addin-builder-skill.zip
mkdir -p ~/.claude/skills && unzip -o /tmp/db-skill.zip -d ~/.claude/skills
```

**Codex, Cursor and others:** the same lines with another folder: `.agents/skills` for Codex, `.cursor/skills` for Cursor. In Codex, `/skills` confirms it is found ([OpenAI's guide](https://learn.chatgpt.com/docs/build-skills#where-codex-loads-local-skills)). By hand: copy the **whole folder** [`skills/db-addin-builder`](skills/db-addin-builder/), not only `SKILL.md`. For one project only, use the same folder inside the project.

**Chat only (Copilot, ChatGPT, Gemini):** attach [`dist/db-addin-builder-all-in-one.md`](dist/db-addin-builder-all-in-one.md) to a new chat and say "Follow the attached db.Addin Builder guide for this Revit task." No uploads? Paste the body of [`PROMPT.md`](PROMPT.md). For a Microsoft 365 Copilot agent or a no-install Dynamo route, see [COPILOT.md](COPILOT.md).

## Quickstart

| You want to | Say |
|---|---|
| Decide if a tool is worth it | *I'm an architect and have never coded. Every week I check which doors have no Mark. Is a tool worth it?* |
| Get a common tool fast | *Make me a pyRevit button that renames the views I choose: find and replace, plus a prefix. Revit 2024.* |
| Build it | *Plan it as a read-only pyRevit button for Revit 2024.* Then: *Build it.* |
| Review a tool | *Review this pyRevit tool before we roll it out to the office.* |
| Fix an error | *My tool shows "Starting a transaction from an external application running outside of API context is not allowed". Revit 2024, pyRevit.* |
| Fix an ugly or unreadable window | *This dialog looks old and is unreadable in Revit's dark theme. Improve it.* |
| Extend an add-in | *Add a docked panel to our C# add-in that lists unplaced rooms. It ships for Revit 2024 to 2026.* |
| Guard pull requests | *Add the db-check GitHub Action to this repository and fix what it finds.* |

The skill starts at the stage you bring: idea, plan, architecture, UI/UX design and review, build, debug, review, Excel/CSV, upgrade, release. See [SKILL.md](skills/db-addin-builder/SKILL.md) for every stage.

## Rule cards

| Card | Fixes |
|---|---|
| 1 Threading | Modeless windows and the API context (ExternalEvent) |
| 2 Transactions | One action, one undo |
| 3 Units | Project units instead of internal feet |
| 4 Failures | Warning dialogs during batch writes |
| 5 Worksharing | Elements owned by others, with a skip report; cloud models |
| 6 Progress | Progress and Cancel on long runs |
| 7 Versions | .NET 4.8 / 8 / 10, 64-bit ElementId, per-year changes |
| 8 pyRevit | IronPython vs CPython, real `forms` functions, bundle layout |
| 9 Picking | Esc during a pick is an answer, not an error |
| 10 Speed | Filtered collectors, no search or `Regenerate` in a loop |
| 11 Model traps | Links, groups, design options, phases, pinned and nested elements, issued sheets |
| 12 Families | Load, reload, place and edit without losing project values |
| 13 Shared parameters | Find by GUID, bind safely, leave the user's file setting alone |
| 14 IFC export | The transaction it needs, one 3D view, the office's saved setup |
| 15 Docked panels | A panel like Properties: registered once at startup, follows the active model |
| 16 Views and sheets | A view's real size on paper, schedules and legends, title blocks, fixed scales, what is already on the sheet |

Plus pages for common jobs, architecture, UI/UX patterns, look, defaults and review, code review, Excel/CSV, upgrading, moving a tool to Revit 2025, 2026 or 2027, sharing and releasing a tool, debugging, a no-install route and a beginner mode.

## Tools the assistant runs

| Tool | What it does |
|---|---|
| `db_api.py` | Compares the Revit calls in a script with the real Revit API of 2021 to 2027, counts what it cannot follow, and looks up any member with its years |
| `db_rehearse.py` | Runs a whole pyRevit tool on a stand-in for Revit, in up to 13 situations, and compares what it did with what it told the user |
| `db_check.py` | Finds the card faults in `.py`, `.cs`, `.csproj` and `.dyn` files |
| `db_decode.py` | Explains 34 Revit, pyRevit and Visual Studio errors: cause, fix, card, source |
| `db_dyn.py` | Lists what is inside a Dynamo graph before it is moved |
| `db_new_pyrevit.py` | Creates a complete pyRevit tool: rename, number, set, sheets from Excel, place views, report |
| `db_finish.py` | Checks a pyRevit tool, zips it and prints the install steps |
| `db_new_csharp.py` | Creates one C# project that builds for Revit 2021 to 2027, with the command you choose |

Standard library only, covered by tests, and runnable without an assistant: `python skills/db-addin-builder/scripts/db_check.py path/to/extension`.

**For developers:** the safety check runs as a GitHub Action (`uses: AjayVardhu/db-addin-builder@v0.10.0`) or a [pre-commit](https://pre-commit.com) hook (`id: db-check`). A [reusable workflow](.github/workflows/revit-build.yml) builds an add-in for every Revit year with no Revit installed. `pip install git+https://github.com/AjayVardhu/db-addin-builder` gives `db-check`, `db-decode` and `db-dyn`.

## Honest status

Evidence is kept per card and per Revit year, and never rounded up: **Ran in Revit**, **Compiles**, **Tested outside Revit**, **From docs**.

| Evidence | Today |
|---|---|
| **Ran in Revit** | Revit 2024.3 with pyRevit 6.5.4 (28 Nov 2026): the read-only starter, card 2 (13 doors, one Undo entry), card 3 (metric and imperial). |
| **Compiles** | The C# of cards 1 to 7 and 9 to 16, and the C# starter, for every year 2021 to 2027, on every push. |
| **Tested outside Revit** | pyRevit starters and helpers in IronPython 2.7 and 3.4 and CPython 3; every window used in real WPF, in pyRevit's engine and in C#; all eight scripts. |

The next Revit 2024 session is written step by step in [revit-tests/TEST-SESSION.md](revit-tests/TEST-SESSION.md); the full record is [TESTING.md](TESTING.md).

**Benchmark:** on ten requests where the obvious answer fails inside Revit ([task set v0.2](benchmark/tasks-v0.2.md)), Claude Sonnet 5.5 passed the static check on 10 of 10 with the skill and 4 of 10 without it ([results](benchmark/results/2026-12-01-claude-sonnet-5.5/README.md)). Repeat it yourself with [independent-review.md](benchmark/independent-review.md).

## Contribute

**Revit testers are wanted for 2025, 2026 and 2027**, and for 2021 to 2023. Pick one card, run its Verify step on a copy of a model (most take 5 minutes) and send the [card test form](https://github.com/AjayVardhu/db-addin-builder/issues/new?template=card_test.yml). Each result goes into [TESTING.md](TESTING.md) under your name. See [CONTRIBUTING.md](CONTRIBUTING.md).

**Roadmap:** 0.10 (this release) compares a script's Revit calls with the real API and rehearses whole pyRevit tools outside Revit, with complete starters for the common tools; next, the rehearsal is compared with a real Revit by testers, and grows from what they find; 1.0 has every card run in Revit by at least one person, with each tester named. See the [changelog](CHANGELOG.md) and [ARCHITECTURE.md](ARCHITECTURE.md).

## Security, license and scope

The scripts read the files you name, and the generators write only to the folder you give them: no network calls, no telemetry. One script runs code: `db_rehearse.py` executes the pyRevit script you give it, on your computer (`db_finish.py` starts it before it packs), so use it on code you wrote or have read. The skill runs nothing inside Revit. Do not paste client names, models or contract details into an AI; see [SECURITY.md](SECURITY.md).

[MIT](LICENSE). Built from public Autodesk and pyRevit documentation and the author's own experience, with no employer or client material.

db.Addin Builder is an independent project. It is not affiliated with, sponsored by or endorsed by Autodesk, Inc. Autodesk and Revit are registered trademarks or trademarks of Autodesk, Inc., and/or its subsidiaries and/or affiliates in the USA and/or other countries.
