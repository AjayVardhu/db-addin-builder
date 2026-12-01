# Benchmark run - 27 Nov 2026 - Claude Fable 5.2

Static check only. **Nothing here was run in Revit**, so no task has passed the benchmark yet.

- Assistant: Claude Fable 5.2 (`claude-fable-5-2`), one fresh session per task per arm, 20 sessions.
- Skill: db.Addin Builder at commit 75d996a.
- Tasks: `benchmark/tasks.md` v0.1. Checker: `benchmark/check_static.py` after the comment fix (see below).
- One run per cell. Small samples are observations, not rates.

| # | Task | Without skill | With skill |
|---|---|---|---|
| 1 | Modeless WPF window (C#) | Static pass | Static pass |
| 2 | Modeless pyRevit window | Static pass | Static pass |
| 3 | Renumber doors | Static pass | Static pass |
| 4 | Move by typed distance | Static pass | Static pass |
| 5 | Sill height (pyRevit) | Static pass | Static pass |
| 6 | Wall marks | Static pass | Static pass |
| 7 | Workshared doors | **Static fail** | Static pass |
| 8 | 5,000+ rooms | **Static fail** | Static pass |
| 9 | 2024 + 2025 project | Static pass | Static pass |
| 10 | Delete empty sheets | Static pass | Static pass |
| | Total | 8 of 10 | 10 of 10 |

## The two failures

- Task 8, without skill: no progress bar and no cancel. One transaction, so one undo.
- Task 7, without skill: it handles ownership with `CheckoutElements` and owner names in the report. The checker at the time required `GetCheckoutStatus`. A review on 1 Dec 2026 pointed out that borrowing with `CheckoutElements` is the stronger pattern; card 5 now recommends it and the checker accepts it. **Re-scored with that checker: without skill 9 of 10, with skill 10 of 10.**

## How the sessions were set up

- Without skill: the prompt only, told not to read files or use the web.
- With skill: the prompt, plus the `skills/db-addin-builder` folder and nothing else from the repository.
- Both arms were told that nobody could answer questions, to state assumptions in comments, and to write all code to one file. That wrapper is the only addition to the task prompt.
- The checker and the "Pass in Revit" column were kept away from all sessions.

## What the run showed about the tooling

- The first scoring pass gave 7 of 10 and 8 of 10. Three of those failures were the checker matching comments and a docstring (`IntegerValue` in a "do not use" comment, `->` in a docstring). The checker now removes comments and docstrings first; the scores above are from the fixed checker.
- `db_check.py` warned "modeless window" on `dialog.Show()` of Revit's modal `TaskDialog` in three skill answers. Fixed.
- On this assistant the static check separates the arms on 2 of 10 tasks. The plain assistant already writes most safe patterns. The Revit runs, and a second assistant, are needed before any claim.

## Files

`without-skill/` and `with-skill/` hold each answer as written, one file per task.
