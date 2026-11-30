<p align="center">
  <img src="assets/brand/logo.png" alt="" width="96" height="96">
</p>

<h1 align="center">db.Addin Builder</h1>

<p align="center">
  <b>Build and review Revit tools with an AI assistant.<br>Check model scope, Undo, project units and what was actually tested.</b>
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
  <img src="https://img.shields.io/badge/version-0.6%20preview-12161D.svg" alt="Version 0.6 public preview">
</p>

db.Addin Builder is an open-source AI skill for anyone who builds tools for Autodesk® Revit®: architects and BIM coordinators who have never coded, and developers who ship add-ins to whole offices. It works in **C#, pyRevit and Dynamo**, for **new tools, half-built tools and tools that already exist**, at every stage from the first idea to the release.

- **The rule cards** tell the assistant the Revit rules general coding knowledge misses.
- **The scripts** flag known code patterns, look up likely error causes and generate starter projects.
- **The evidence** says, card by card, what has run in Revit, what compiles, and what comes from Autodesk's documentation.
- **You** describe the job in Revit terms and run the result in Revit.

> **Public preview:** Selected pyRevit workflows ran in Revit 2024.3. C# compile coverage is not an in-Revit result. For your first try, use the read-only example on a disposable synthetic model. See [what is still pending](#honest-status).

## The problem

Ask an AI for a Revit tool and the code usually compiles. Then, inside Revit:

- the floating window crashes Revit when you click Apply
- Ctrl+Z undoes 1 of 200 changes
- you type 100 mm and the wall moves 30 metres
- fifty warning dialogs appear in a row
- on a workshared model, half the elements are silently missed
- on a big model Revit shows "Not Responding" and the user ends the process
- it loads in Revit 2024 and fails in 2025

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

For a single project, copy the folder into `<project>/.agents/skills/` instead. In Codex CLI or the IDE extension, use `/skills` or type `<p align="center">
  <img src="assets/brand/logo.png" alt="" width="96" height="96">
</p>

<h1 align="center">db.Addin Builder</h1>

<p align="center">
  <b>Build and review Revit tools with an AI assistant.<br>Check model scope, Undo, project units and what was actually tested.</b>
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
  <img src="https://img.shields.io/badge/version-0.6%20preview-12161D.svg" alt="Version 0.6 public preview">
</p>

db.Addin Builder is an open-source AI skill for anyone who builds tools for Autodesk® Revit®: architects and BIM coordinators who have never coded, and developers who ship add-ins to whole offices. It works in **C#, pyRevit and Dynamo**, for **new tools, half-built tools and tools that already exist**, at every stage from the first idea to the release.

- **The rule cards** tell the assistant the Revit rules general coding knowledge misses.
- **The scripts** flag known code patterns, look up likely error causes and generate starter projects.
- **The evidence** says, card by card, what has run in Revit, what compiles, and what comes from Autodesk's documentation.
- **You** describe the job in Revit terms and run the result in Revit.

> **Public preview:** Selected pyRevit workflows ran in Revit 2024.3. C# compile coverage is not an in-Revit result. For your first try, use the read-only example on a disposable synthetic model. See [what is still pending](#honest-status).

## The problem

Ask an AI for a Revit tool and the code usually compiles. Then, inside Revit:

- the floating window crashes Revit when you click Apply
- Ctrl+Z undoes 1 of 200 changes
- you type 100 mm and the wall moves 30 metres
- fifty warning dialogs appear in a row
- on a workshared model, half the elements are silently missed
- on a big model Revit shows "Not Responding" and the user ends the process
- it loads in Revit 2024 and fails in 2025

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

 and select `db-addin-builder` to confirm discovery. If it does not appear, restart Codex. See [OpenAI’s skill discovery guide](https://learn.chatgpt.com/docs/build-skills#where-codex-loads-local-skills).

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

> My tool shows "Starting a transaction from an external application running outside of API context is not permitted". Revit 2024, pyRevit.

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

It starts from the tested pyRevit starter, runs the safety check and gives you whole files with exact folder paths.

✅ **4. Test** - run it in Revit on a test model and paste back what you see. Read-only first, then the version that writes.

## How it works

| Part | What it holds | What it does |
|---|---|---|
| **Rule cards** | 10 cards, each with the symptom, the wrong code AI usually writes, the right pattern in C# and pyRevit, and a check in Revit | Stops the faults that compile but fail inside Revit |
| **Stage guides** | Plan review, architecture, UX defaults, UX review, code review, upgrade, data exchange, debugging, beginner mode, no-install route | Starts the work at the stage you bring |
| **Scripts** | Safety check, error decoder, Dynamo inspector, pyRevit and C# project generators | Checks and builds, so nothing relies on memory |
| **Evidence log** | Ran in Revit, Compiles, Tested outside Revit, From docs, per card and per Revit year | Tells you what has really been tested |

**When the assistant gets stuck**, the skill tells it what to do instead of guessing: check the fact for your exact Revit year in Autodesk's or pyRevit's documentation, name the two likeliest causes, run or give you the smallest test that tells them apart, carry on with the parts that are safe, and keep any write to your model switched off until the doubt is settled. It then writes a status note so you, another assistant or a new chat can continue where it stopped ([verify-and-resume.md](skills/db-addin-builder/references/verify-and-resume.md)).

## Choose your stage

You never have to follow every stage. Start wherever you are; the skill does that stage and does not make you repeat earlier ones.

| Stage | Use it to... |
|---|---|
| 💡 [**Idea**](skills/db-addin-builder/references/plan-review.md) | Decide whether a tool is worth building, or whether Revit or your office already does the job |
| 🧭 [**Plan**](skills/db-addin-builder/references/plan-review.md) | Choose pyRevit, C#, Dynamo or a no-install route; one run from click to result; the risks and the first test |
| 🏗️ [**Architecture**](skills/db-addin-builder/references/architecture.md) | Structure a team tool or product: logic apart from Revit calls, startup, data, settings, events, one codebase for every Revit year |
| 🎨 [**UI design**](skills/db-addin-builder/references/ux-defaults.md) | Design a dialog, window or ribbon button with scope, preview, units and Revit's own words |
| 🖼️ [**UI review**](skills/db-addin-builder/references/ux-review.md) | Score a screenshot or XAML against 21 checks and get exact before-and-after changes |
| 🛠️ [**Build**](skills/db-addin-builder/SKILL.md) | Get code from tested starters, checked by the safety script before you see it |
| 🧩 [**Continue**](skills/db-addin-builder/SKILL.md#0-start-where-the-user-is) | Extend a half-built or existing tool without breaking what already works |
| 🩺 [**Debug**](skills/db-addin-builder/references/errors.md) | Decode an error from Revit, pyRevit, Visual Studio or a build: cause, fix and a check |
| 🔍 [**Review**](skills/db-addin-builder/references/review.md) | Rank findings by harm to the user and the model, with a clear verdict |
| 📊 [**Excel and CSV**](skills/db-addin-builder/references/data-exchange.md) | Export a list, edit it in Excel and bring it back safely |
| 🔁 [**Upgrade**](skills/db-addin-builder/references/upgrade.md) | Move a Dynamo graph to pyRevit or C#, or a tool to a newer Revit year |
| 🚀 [**Release**](skills/db-addin-builder/references/versions.md) | Build for each Revit year, install for an office, and state which years have evidence |
| 🧱 [**Stuck**](skills/db-addin-builder/references/verify-and-resume.md) | Cross-check, test the likeliest causes, continue the safe parts and hand over cleanly |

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

**Next to be run in Revit.** These are built, compile or pass their tests outside Revit, and have a written Revit test ready. Results are added to [TESTING.md](TESTING.md) as each one runs:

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

## Learn more

- [SKILL.md](skills/db-addin-builder/SKILL.md): what the assistant reads, start to finish.
- [TESTING.md](TESTING.md): the evidence log, per card and per Revit year.
- [revit-tests/TEST-SESSION.md](revit-tests/TEST-SESSION.md): the next tests in Revit, step by step.
- [benchmark/independent-review.md](benchmark/independent-review.md): how to compare answers with and without the skill.
- [CHANGELOG.md](CHANGELOG.md): what changed and when.

## Security and privacy

- **The scripts are local.** `db_check.py`, `db_decode.py` and `db_dyn.py` only read the files you name and print a report. The two generators write only into the folder you give them. No packages, no network calls, no telemetry. They are short; read them.
- **The skill itself is text.** It guides an assistant; it runs nothing inside Revit. As with any code, try a new tool on a test model before using it on a live project.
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
