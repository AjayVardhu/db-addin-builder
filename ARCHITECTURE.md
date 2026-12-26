# Architecture

How db.Addin Builder is put together: what the assistant reads, when it reads it, what runs, and how the repository keeps every copy of a rule in step. Read this before changing the skill.

## The flow

```mermaid
flowchart LR
    U[User request] --> S[SKILL.md<br>router]
    S -->|only the cards the task needs| C[Rule cards and stage guides<br>references/*.md]
    S -->|new tool| A[Starters<br>assets/ + generators]
    C --> K[Scripts the assistant runs<br>db_check, db_decode, db_dyn]
    A --> K
    K --> R[Answer: code, checks, the test to run in Revit]
    C -. mirrored .-> CC[compile-check/Cards.cs]
    CC --> CI[CI: compiles for Revit 2021 to 2027]
    K --> T[tests/]
    C --> B[benchmark/]
```

## How the skill loads

The skill is built for progressive loading, so a long chat does not carry pages the task does not use.

| Layer | Size | When the assistant reads it |
|---|---|---|
| `SKILL.md` front matter (name, description) | 1 paragraph | Always: the host uses it to decide whether the skill applies |
| `SKILL.md` body | about 150 lines | When the skill applies: the stage table (section 0), the questions to ask first (section 1), the **card index** (section 2), the twelve always-on rules (section 3), the checks before handing code over (sections 4 to 6) and what to do beyond the skill's scope (section 7) |
| `references/*.md` | 41 pages, one job each | Only the pages whose row in the card index matches the task. A request to add a shared parameter opens card 13 and nothing about IFC or docked panels |
| `scripts/*.py` | 8 scripts, `db_model.py` (the stand-in for Revit that `db_rehearse.py` uses) and the API index `revit_api.xz` | Run, not read: the assistant calls them and reads their output |
| `assets/` | starters and helpers | Copied into the user's project when a new tool starts |

`SKILL.md` is the router. Its twelve always-on rules stay in it on purpose: they are the faults that cost the most (wrong API context, several Undo entries, internal units, raw exceptions), and they must hold even when the assistant opens no card.

Two other forms exist for hosts without skill support. Neither is loaded by a host that supports skills:

- `PROMPT.md`: the short form, under 8,000 characters, for custom instructions and chats.
- `dist/db-addin-builder-all-in-one.md`: every page in one file, for chats that accept an attachment but not a skill.
- `dist/db-addin-builder-skill.zip`: the skill folder for Claude.ai's skill upload, built by `python tools/make_skill_zip.py`.

## Repository map

| Folder | What it holds |
|---|---|
| `skills/db-addin-builder/` | The skill: `SKILL.md`, `references/` (16 rule cards and the stage guides), `scripts/`, `assets/` |
| `compile-check/` | `Cards.cs`, the C# of every card in one project, compiled by CI against each Revit year's API |
| `tests/` | Unit tests for the scripts, the starters and the cards' code; checks that generated files are current |
| `revit-tests/` | The written test session for Revit, and the test buttons it installs |
| `benchmark/` | Task sets, the static checkers, and each run's answers and results |
| `dist/` | Generated single-file version |
| `.github/` | CI (`checks.yml`), the reusable build workflow (`revit-build.yml`), issue forms |
| `TESTING.md` | The evidence log: what ran in Revit, what compiles, what is from documentation, per card and per year |

## One source for each fact

Each rule has one source file. Everything else is generated from it, or checked against it on every push.

| Source | Derived copy | How it stays in step |
|---|---|---|
| `SKILL.md` + `references/*.md` | `dist/db-addin-builder-all-in-one.md` | `python tools/make_single_file.py`; `tests/check_package.py` fails when the file is out of date |
| `scripts/db_check.py` | `references/safety-check.md` | `python scripts/db_check.py --rules-md`; a test fails when it differs |
| `scripts/db_decode.py` | `references/errors.md` | `python scripts/db_decode.py --md`; a test fails when it differs |
| C# in `references/*.md` | `compile-check/Cards.cs` | A test fails when a public method on a card is missing from `Cards.cs` or its parameters differ; CI compiles `Cards.cs` for 2021 to 2027 |
| `references/*.md` | `PROMPT.md` | Hand-written short form. A rule changed on a card is changed in its numbered line in `PROMPT.md` in the same pull request; `tests/check_package.py` holds the 8,000-character limit |
| `assets/pyrevit/` | the test extension | `tools/make_test_extension.py` builds it in CI from the same files |
| `TESTING.md` | README "Honest status" | The README summarises; `TESTING.md` is the record |

`README.md` and `COPILOT.md` describe the skill and how to install it; they hold no rule that is not on a card.

## What runs on every push

`checks.yml`: the package checks above; the C# of `Cards.cs`, the CSV helper and the generated C# starter compiled for Revit 2021 to 2027; the starter's installer on Windows; the pyRevit starters and helpers in IronPython 2.7.12, IronPython 3.4.2, CPython 3.8 and 3.12; the dialog's XAML loaded by WPF; the test extension built; all unit tests.

Nothing in CI runs Revit. Behaviour inside Revit is settled only by a run in Revit, recorded in `TESTING.md` with the date, build and tester.

## Adding a card

1. Write `references/<name>.md` with the sections the other cards use: Status, Symptom, Why, Wrong code AI usually writes, Right pattern (C# and pyRevit), Rules, Sources, Verify.
2. Add its row to the card index in `SKILL.md` section 2 (a test fails if a page is not routed or has no Status line).
3. Copy its C# into `compile-check/Cards.cs`, with `#if PRE2022` / `PRE2024` where years differ.
4. If the card's fault can be seen in code, add a rule to `db_check.py`, regenerate `safety-check.md`, and add a test that the card's wrong code is caught and its right pattern is clean.
5. Add a line to `PROMPT.md`, a row to the README card table, the card to `.github/ISSUE_TEMPLATE/card_test.yml`, and its rows to `TESTING.md`.
6. Run `python tools/make_single_file.py` and the tests, then open a pull request.
