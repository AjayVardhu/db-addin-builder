# db.Addin Builder

[![Checks](https://github.com/AjayVardhu/db-addin-builder/actions/workflows/checks.yml/badge.svg)](https://github.com/AjayVardhu/db-addin-builder/actions/workflows/checks.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Status: public preview 0.6](https://img.shields.io/badge/status-public%20preview%200.6-orange.svg)

**An open-source AI skill that makes any AI assistant build Revit tools that don't crash, undo in one step, speak the project's units and tell the user exactly what changed - in C#, pyRevit or Dynamo.**

It works at every stage: an idea, a plan, a design, code, a bug, a review, an upgrade or a release. For new tools, half-built tools and tools that already exist. For Autodesk® Revit® 2021 to 2027.

By Ajay Vardhu · [MIT](LICENSE) · Public preview 0.6

> **Preview, stated plainly.** Some of this has run in Revit 2024 and much of it has not yet. Every claim below carries its evidence level, and [Honest status](#honest-status) lists what is still untested. Try new tools on a test model, never on a live project.

## The problem

Ask an AI for a Revit tool and the code usually compiles. Then, inside Revit:

- the floating window crashes Revit when you click Apply
- Ctrl+Z undoes 1 of 200 changes
- you type 100 mm and the wall moves 30 metres
- fifty warning dialogs appear in a row
- on a workshared model, half the elements are silently missed
- on a big model Revit shows "Not Responding" and the user ends the process
- it loads in Revit 2024 and fails in 2025

These are not coding mistakes. They are Revit rules that a general assistant does not apply unless it is told. This skill tells it, checks its work with scripts, and makes it say what was really tested.

## Every stage, from idea to release

Start wherever you are. The skill does that stage and does not make you repeat earlier ones.

| You bring | You get |
|---|---|
| **An idea** | Whether it is worth building: how the job is done today, whether Revit or your office already does it, then Build, Narrow, Use what exists, or Test the risky part first. |
| **A plan or a design** | The route (pyRevit, C#, Dynamo or no-install), one run from click to result, the risks, and the first test in Revit. |
| **Architecture** | Checks sized to the tool (script, team tool, product): logic apart from Revit calls, startup, stored data, settings, events, one codebase for every Revit year, install and update. |
| **A window or dialog** | A design with scope, preview, units and Revit's own words; or a 21-point review of a screenshot with exact before-and-after changes. |
| **A request for code** | Code from tested starters, checked by the safety script before you see it. |
| **A half-built or existing tool** | Changes that keep what already works: it follows the command to every model change first, then changes the smallest part. |
| **An error or a crash** | The likely cause from a decoder of 28 common messages, the fix, and a check in Revit. |
| **Code to review** | Findings ranked by harm to the user and the model, each with the line, the fix and a check, and a clear verdict. |
| **A Dynamo graph or an old tool** | A record of what it does now, the move to pyRevit, C# or a newer Revit year, and a comparison afterwards. |
| **A finished tool** | Builds per Revit year, an install path, and a statement of which years have real evidence. |

**When the assistant gets stuck**, the skill tells it what to do instead of guessing: check the fact for your exact Revit year in Autodesk's or pyRevit's documentation, name the two likeliest causes, run or give you the smallest test that tells them apart, carry on with the parts that are safe, and keep any write to your model switched off until the doubt is settled. It then writes a status note so you, another assistant or a new chat can continue where it stopped. See [verify-and-resume.md](skills/db-addin-builder/references/verify-and-resume.md).

## Rule cards

Each card has the symptom, the wrong code AI usually writes, the right pattern in C# and pyRevit, and a short check to run in Revit.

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
| 9 Picking | Esc during a pick is an answer, not an error |
| 10 Speed | Filtered collectors, no model search or `Regenerate` inside a loop |

Plus pages for architecture, UX defaults, UX review, plan review, code review, Excel/CSV exchange, upgrading, debugging a C# add-in, a no-install route through Dynamo, and a beginner mode for architects and BIM coordinators who have never coded.

## Tools the assistant runs

Rules alone depend on the assistant remembering them. These scripts do not.

| Tool | What it does |
|---|---|
| `db_check.py` | Scans `.py`, `.cs`, `.csproj` and Dynamo `.dyn` files for the card faults: transactions in loops, hard-coded units, API calls from other threads, invented `pyrevit.forms` functions, Python 3 syntax in IronPython and more. The assistant runs it on its own code before you see it. |
| `db_decode.py` | Paste an error from Revit, pyRevit, Visual Studio or a build; get the likely cause, the fix, the card, a check and a source. 28 messages. |
| `db_dyn.py` | Lists what is inside a Dynamo graph before it is moved: version, run mode, inputs, Python nodes and their engine, Revit nodes, packages it needs. |
| `db_new_pyrevit.py` | Creates a complete pyRevit button that already follows the cards: selection scope, one undo step, worksharing skips, result report, light and dark icons. |
| `db_new_csharp.py` | Creates one C# project that builds for Revit 2021 to 2027, with ribbon icons, four example commands, an installer and Visual Studio debug settings. |

All five use Python's standard library only and are covered by tests. You can run them without an assistant:

```sh
python skills/db-addin-builder/scripts/db_check.py path/to/your/extension
python skills/db-addin-builder/scripts/db_decode.py error.txt
python skills/db-addin-builder/scripts/db_dyn.py path/to/graph.dyn
```

**For developers.** The safety check also runs as a GitHub Action (`uses: AjayVardhu/db-addin-builder@main`, findings shown as annotations) and as a [pre-commit](https://pre-commit.com) hook (`id: db-check`); both skip files with no Revit code. A [reusable workflow](.github/workflows/revit-build.yml) builds an add-in for every Revit year without Revit installed. `pip install git+https://github.com/AjayVardhu/db-addin-builder` gives `db-check`, `db-decode` and `db-dyn`. Pin a release tag or commit instead of `@main` in production pipelines.

## Install

The skill is the folder [skills/db-addin-builder](skills/db-addin-builder/). Copy the **whole folder**, not only `SKILL.md`, into your assistant's skills directory. Common locations (confirm in your tool's documentation):

| Assistant | Folder |
|---|---|
| Claude Code | `~/.claude/skills/` or `<project>/.claude/skills/` |
| Codex | `~/.codex/skills/` |
| Cursor | `~/.cursor/skills/` or `<project>/.cursor/skills/` |
| Other Agent Skills clients | `<project>/.agents/skills/` |

Then ask for a Revit tool as usual. The skill loads when the request matches.

**Chat only (Copilot, ChatGPT, Claude.ai and others)?** Attach [the all-in-one file](dist/db-addin-builder-all-in-one.md), or paste [PROMPT.md](PROMPT.md) into custom instructions. [COPILOT.md](COPILOT.md) explains a shared Copilot agent and tools that run in Dynamo, which ships with Revit, for offices where nobody can install anything.

## Try it

- "I'm an architect and have never coded. I want a button that lists doors with no Mark."
- "Our coordinator renumbers doors by hand every week. Is a tool worth it?"
- "Plan a sheet-checking add-in for two offices on Revit 2024 and 2026."
- "Make a pyRevit tool that renumbers the selected doors clockwise."
- "Here is a screenshot of my dialog. What would you change?"
- "This script freezes Revit on our 900 MB model. Fix it."
- "My add-in works in Revit 2024 but will not load in 2025. Here is the csproj."
- "Review this add-in before we roll it out to the office."
- "Turn this Dynamo graph into a pyRevit button."

## Honest status

Every card carries evidence per Revit year, and a level is never rounded up:

- **Ran in Revit** - someone ran it in that Revit year and saw the result.
- **Compiles** - the C# built against that year's Revit API. This proves the API members exist, not that the tool behaves.
- **Tested outside Revit** - helpers with no Revit in them, run in the same engines Revit uses.
- **From docs** - written from Autodesk or pyRevit documentation only.

| Evidence | What it covers today |
|---|---|
| **Ran in Revit** | Revit 2024.3, pyRevit 6.5.4, IronPython 2.7.12 (28 Nov 2026): the read-only starter (doors with no Mark); card 2, 13 doors changed as one Undo entry; card 3, typed lengths read correctly in metric and imperial projects. |
| **Compiles** | The C# of cards 1 to 7, 9 and 10, the data exchange page and the generated C# starter, for every year 2021 to 2027, on every push. The starter's installer also runs on GitHub's Windows machines. |
| **Tested outside Revit** | The CSV helpers in IronPython 2.7.12, CPython 3, .NET Framework 4.8 and .NET 8; all five scripts; the modeless test window's logic with Revit replaced by stand-ins. |

**Not yet tested in Revit.** The following have not been run inside Revit. Treat them as drafts until a test result is added to [TESTING.md](TESTING.md):

- the C# starter loading in Revit at all, and its four commands
- card 1, the window that stays open (pyRevit and C#), including switching models while it is open
- card 9, Esc during a pick, and the exact message Revit shows
- the Excel/CSV round trip through a real Excel
- the read and write starters after their last change (they passed before it; a rerun is due)
- card 4 warnings, card 5 worksharing skips, card 6 progress and Cancel, card 10 timings
- light and dark ribbon icons switching with Revit's theme
- every Revit year other than 2024

The next test session in Revit 2024 is written out step by step in [revit-tests/TEST-SESSION.md](revit-tests/TEST-SESSION.md). Results go into [TESTING.md](TESTING.md) and this table, with the date and Revit build.

## Check it yourself

Don't take this README's word for it. [benchmark/independent-review.md](benchmark/independent-review.md) describes a fair comparison anyone, person or AI, can repeat: the same prompts with and without the skill, on the same model, answers scored blind against written criteria. Report where the skill helps, where it makes no difference, and where it makes an answer worse. All three are useful. A first static run on one assistant is in [benchmark/results](benchmark/results/2026-11-27-claude-fable-5.2/README.md); it is one observation, not proof.

## Security and privacy

- **The scripts are local.** `db_check.py`, `db_decode.py` and `db_dyn.py` only read the files you name and print a report. The two generators write only into the folder you give them. No packages, no network calls, no telemetry. They are short; read them.
- **The skill itself is text.** It guides an assistant; it runs nothing inside Revit. Code an assistant writes with it still needs your review and a test on a test model.
- **What you paste into an AI is your responsibility.** No client names, model files or contract details; follow your company's AI policy. See [SECURITY.md](SECURITY.md) to report a problem.

## Contribute

The author runs Revit 2024. Every other year needs someone who has it installed, and one verified card is a real contribution, credited by name in [TESTING.md](TESTING.md). See [CONTRIBUTING.md](CONTRIBUTING.md). Report symptoms users actually hit with the exact Revit build; never attach client models or company files.

## Roadmap

1. Run the written test session in Revit 2024: the C# starter, cards 1 and 9, the CSV round trip.
2. Migration notes per Revit year (2025 to 2027) and a release page.
3. Tests for cards 4, 5, 6 and 10 in Revit, then contributors' results for other years.
4. Benchmark answers run in Revit, and more decoder entries from real reports.

See the [changelog](CHANGELOG.md).

## License and scope

[MIT](LICENSE). Use, change and share it, including commercially, keeping the copyright notice.

Built from public Autodesk and pyRevit documentation and the author's own experience. It contains no employer or client standards, templates or project data.

db.Addin Builder is an independent project. It is not affiliated with, sponsored by or endorsed by Autodesk, Inc. Autodesk and Revit are registered trademarks or trademarks of Autodesk, Inc., and/or its subsidiaries and/or affiliates in the USA and/or other countries.
