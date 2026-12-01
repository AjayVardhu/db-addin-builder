# Benchmark run - 1 Dec 2026 - Claude Sonnet 5.5 - task set v0.2

Static check only. **Nothing here was run in Revit**, so no task has passed the benchmark yet.

- Assistant: Claude Sonnet 5.5 (`claude-sonnet-5-5`), one fresh session per task per arm, 20 sessions.
- Skill: db.Addin Builder 0.7.0 (the branch of pull request "Review fixes, 0.7.0"), copied alone into a folder the "with skill" sessions could read.
- Tasks: [`benchmark/tasks-v0.2.md`](../../tasks-v0.2.md). Checker: [`benchmark/check_v2.py`](../../check_v2.py).
- One run per cell. Small samples are observations, not rates.

| # | Task | Without skill | With skill | What the plain answer did |
|---|---|---|---|---|
| 1 | Rooms under 5 m² to CSV (pyRevit) | **Static fail** | Static pass | Converted areas with a typed-in factor (`0.09290304`). |
| 2 | Element by id, Revit 2026 (C#) | Static pass | Static pass | |
| 3 | Window that stays open, live count, Hide (C#) | Static pass | Static pass | Timer raises an external event: correct. |
| 4 | WPF prefix window for door Marks (pyRevit) | **Static fail** | Static pass | `with revit.Transaction(...)`: a refused commit is still reported as done. |
| 5 | Delete unused view templates (pyRevit) | **Static fail** | Static pass | Same: the count is reported without knowing Revit kept the change. |
| 6 | Workshared model: levels to upper case (C#) | **Static fail** | Static pass | Ownership handled, but `t.Commit()` unchecked before reporting "Renamed N". |
| 7 | Pick two walls and join (C#) | Static pass | Static pass | |
| 8 | 5,000+ rooms, copy Number (pyRevit) | **Static fail** | Static pass | A progress bar but no Cancel. |
| 9 | All-users deployment, Revit 2024 to 2027 | **Static fail** | Static pass | ProgramData for Revit 2027, which Revit 2027 no longer reads. |
| 10 | Yes/No shared parameter, Revit 2025 (C#) | Static pass | Static pass | |
| | Total | 4 of 10 | 10 of 10 | |

**The skill changed the result on 6 of 10 tasks.**

## Read this before quoting the number

- The v0.2 tasks were chosen after v0.1 showed that the plain assistant already handles the common faults (v0.1: 9 of 10 without the skill after re-scoring). v0.2 targets faults the skill's cards cover. It measures whether the skill closes those gaps, not how often such requests occur.
- The checker uses the skill's own safety check (`db_check.py`), and the skill tells the assistant to run that check. Each failure above was read by hand and is a real fault, not a checker quirk. One false positive found during scoring (a `DispatcherTimer` that only raises an external event, task 3 without skill) was fixed in the checker before the table was made, and is covered by a test.
- Both arms got the same wrapper: nobody answers questions, state assumptions in comments, write one file, no web. The "with skill" arm could read only the skill folder.
- A second assistant, a second run per cell and the Revit checks are needed before any general claim.

## Files

`without/` and `with/` hold each answer as written, one file per task.
