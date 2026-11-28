# db.Addin Builder

An AI skill for people who build tools for Autodesk® Revit®.

**db.Addin Builder is built to make any AI assistant write Revit add-ins that don't crash, undo in one step, speak the project's units and tell the user exactly what changed - in C#, pyRevit or Dynamo.** What has been proven in Revit so far is listed under [Honest status](#honest-status).

By Ajay Vardhu. Version 0.6 (preview).

## The problem

Ask an AI for a Revit tool and the code usually compiles. Then, inside Revit:

- the floating window crashes Revit when you click Apply
- Ctrl+Z undoes 1 of 200 changes
- you type 100 mm and the wall moves 30 metres
- fifty warning dialogs appear in a row
- on a workshared model, half the elements are silently missed
- on a big model Revit shows "Not Responding" and the user ends the process
- it loads in Revit 2024 and fails in 2025

These are not coding mistakes. They are Revit rules that a general assistant does not apply unless told.

## What the skill does

It gives the assistant eight runtime rule cards, nine architecture checks, a set of UX defaults and a beginner mode. Each card has the symptom, the wrong code AI usually writes, the right pattern in C# and pyRevit, and a two-minute check to run in Revit.

| Card | Fixes |
|---|---|
| 1 Threading | Modeless windows and the API context (ExternalEvent) |
| 2 Transactions | One action, one undo |
| 3 Units | Project units instead of internal feet |
| 4 Failures | Warning dialogs during batch writes |
| 5 Worksharing | Elements owned by other users, with a skip report |
| 6 Progress | Progress and Cancel on long runs |
| 7 Versions | .NET 4.8, .NET 8, .NET 10, 64-bit ElementId, and a per-year change matrix |
| 8 pyRevit | IronPython vs CPython, real `forms` functions, bundle layout |

## Tools the assistant runs

Rules alone depend on the assistant remembering them. These scripts do not.

| Tool | What it does |
|---|---|
| `scripts/db_check.py` | Scans `.py`, `.cs`, `.csproj` and Dynamo `.dyn` files, or pasted code, for the rule-card faults: transactions in loops, hard-coded units, work on another thread, invented `pyrevit.forms` functions, Python 3 syntax in IronPython scripts, static documents and more. The assistant runs it on its own code before you see it. |
| `scripts/db_decode.py` | Paste an error from Revit, pyRevit, Visual Studio or a build log and get the likely cause, the fix, the card to read, a check in Revit and a source. 22 common messages, each with an Autodesk documentation or forum link and an evidence level. None has been reproduced in Revit by this project yet. |
| `scripts/db_new_pyrevit.py` | Creates a complete pyRevit button from starter files (both starters have run in Revit 2024; see [TESTING.md](TESTING.md)): selection scope, one undo step, worksharing skips, result report, light and dark icons. |

All three use only Python's standard library and are covered by the tests in `tests/`. You can also run them yourself, without an assistant:

    python skills/db-addin-builder/scripts/db_check.py path/to/your/extension
    python skills/db-addin-builder/scripts/db_decode.py error.txt

They need an assistant that can run code. In a plain chat the assistant applies the same rules by reading.

**Architecture checks** scale with the tool (script, team tool, product): logic separated from the API, nothing heavy at Revit startup, no static documents, a deliberate home for data, writable settings and logs, one codebase for all years, library clashes, narrow events, and a real install and update path.

**Beginner mode** is for architects and BIM coordinators building a first tool with AI: whole files with exact folder paths, one step at a time, plain words, safety rules for trying a tool on a model, and what to copy when something fails.

**Any stage.** Bring a rough idea, a design, a request for code, a failing script, working code to review, or a finished tool to release. The skill starts at the stage you ask for and does not make you repeat earlier ones.

## Honest status

Every card carries evidence per Revit year: `From docs`, `Compiles` (C# built against that year's API in CI), or `Ran in Revit`. A level is never rounded up.

Ran in Revit so far (Revit 2024.3, pyRevit 6.5.4, IronPython 2.7.12, 28 Nov 2026):

| What | Result |
|---|---|
| Read starter (lists doors with no Mark, changes nothing) | Passed |
| Card 2, pyRevit: 13 doors changed as one named Undo entry, one Ctrl+Z reverts all | Passed |
| Card 3, pyRevit: typed lengths read by Revit in metric and imperial projects (`1000`, `1.5m`, `3' 0"`, `900mm`), bad input rejected | Passed |

Everything else, including all C# and Dynamo code and every other Revit year, is not yet run in Revit. The C# patterns of cards 1 to 7 compile against the API of every year from 2021 to 2027. The full log is in [TESTING.md](TESTING.md). Treat the rest as drafts until that table fills in.

## Revit versions

The skill targets Revit 2021 to 2027 and tells the assistant how to write one codebase for several years. The author runs Revit 2024. Other years are checked by compiling against their API and by contributors who have them installed: see [CONTRIBUTING.md](CONTRIBUTING.md).

## Security and privacy

- **The scripts are local and read-only by default.** `db_check.py` and `db_decode.py` only read the files you name and print a report. `db_new_pyrevit.py` writes only into the folder you give it with `--out`. All three use Python's standard library only: no packages to install, no network calls, no telemetry. Read them; they are short.
- **The skill itself is text.** It tells an assistant how to write Revit code; it does not run anything inside Revit. Code an assistant writes with it still needs your review and a test on a copy of the model.
- **What you paste into an AI is your responsibility.** Do not paste client names, model files or contract details; follow your company's AI policy. The skill reminds beginners of this (see `references/beginner.md`).

## Install

The skill is the folder [skills/db-addin-builder](skills/db-addin-builder/SKILL.md). Copy that whole folder into your assistant's skills directory. Common locations (confirm in your tool's documentation):

| Assistant | Folder |
|---|---|
| Claude Code | `~/.claude/skills/` or `<project>/.claude/skills/` |
| Codex | `~/.codex/skills/` |
| Cursor | `~/.cursor/skills/` or `<project>/.cursor/skills/` |
| Other Agent Skills clients | `<project>/.agents/skills/` |

Then just ask for a Revit tool as usual. The skill loads when the request matches.

**No skill support, no pyRevit, no GitHub?** See [COPILOT.md](COPILOT.md). It covers offices where people only have a chat assistant such as Microsoft 365 Copilot Chat: a shared agent or a pasted prompt ([PROMPT.md](PROMPT.md)), and tools that run in Dynamo, which ships with Revit.

## Try it

- "Make a pyRevit tool that renumbers the selected doors clockwise."
- "Build a C# modeless window that edits the Comments of whatever I select."
- "My add-in works in Revit 2024 but will not load in 2025. Here is the csproj."
- "This script freezes Revit on our 900 MB model. Fix it."
- "I'm an architect, I've never coded. I want a button that lists doors with no Mark."
- "Review how this add-in is structured before we roll it out to the office."

## Benchmark

[benchmark/tasks.md](benchmark/tasks.md) lists ten tasks chosen because assistants commonly get them wrong. `benchmark/check_static.py` does a first automatic pass on the generated code; the Revit run decides. A first static run on one assistant is in `benchmark/results/`. It is an observation from one run per task, not proof; no benchmark answer has been run in Revit yet.

## Roadmap

One skill covers every stage. Next, in order: finish running the cards in Revit 2024 (cards 1, 4, 6, 7 and 5 remain), run the benchmark answers in Revit, reproduce the decoder's most common errors in Revit, then add a C# starter.

## License

[MIT](LICENSE). Use, change and share it, including commercially, keeping the copyright notice.

## Scope

Built from public Autodesk and pyRevit documentation and the author's own experience. It contains no employer or client standards, templates or project data.

db.Addin Builder is an independent project. It is not affiliated with, sponsored by or endorsed by Autodesk, Inc. Autodesk and Revit are registered trademarks or trademarks of Autodesk, Inc., and/or its subsidiaries and/or affiliates in the USA and/or other countries.
