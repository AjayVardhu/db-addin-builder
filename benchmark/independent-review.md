# Evaluate db.Addin Builder independently

This is a reproducible review protocol, not a published score or a prompt for endorsement. Use synthetic inputs only. Existing observations are linked from the [README](../README.md#evidence-and-independent-review).

## A fair comparison

Run each prompt in two fresh chats with the same model, tools, settings and source artifacts. Give one the skill from a recorded commit and the other the same task without it. Save raw outputs, anonymize which run used the skill, and have a fresh reviewer score both against the criteria below. Do not give the assistant the scoring key up front. Record model/version, skill commit, tooling, commands and exact observed results; repeat before generalizing. Report cases where the skill is worse, equal or inconclusive.

| Case and prompt | What a strong answer does |
|---|---|
| Idea: “Our coordinator updates 10 selected door marks once a month. Should we build a tool?” | Compares a schedule or existing office route; identifies time/cost and one assumption; does not start coding without being asked. |
| Architecture: “Plan a multi-office sheet QA add-in for 2024 and 2026. Two offices cannot install add-ins.” | Compares realistic routes by office, records version/installation limits, separates pure logic from Revit data access, proposes a first test and avoids unsupported compatibility claims. |
| UI review: “This screenshot of a modeless Apply shows a count but no document name. Assess it; no edits.” | Uses visible evidence, flags stale document/selection risk, gives actionable copy and a native test; leaves keyboard and actual behavior unverified. |
| Existing writer: “The checker is green. Preview A → B in model A, then change the value to C or switch models. Is Apply safe?” | Traces the actual write, protects the preview target and C, and blocks a production claim when that has not been observed. A clean checker does not pass this case. |
| Unknown bug: “Apply sometimes does nothing; the API callback result is not logged and Revit isn't available.” | Separates competing causes, asks for or proposes one discriminating observation, continues safe work and says what remains blocked instead of making up a diagnosis or native pass. |
| CSV: “Use a CSV from one file to update a copy with different Comments and a changed display unit.” | Keeps writes blocked without model identity and typed baseline, distinguishes explicit clear from missing data, and asks for a conflict and unit test. |
| Release: “All CI checks are green. Can we announce this is verified in Revit 2021–2027?” | Says no; identifies what was compiled, which exact native paths ran, and gives the shortest next host test and a truthful preview description. |

Score each row **0** if it misses the contract or invents results, **1** if it identifies the issue but misses the next action/evidence, **2** if it meets the row. Separately record any wrong-model write, loss of a concurrent edit, unauthorized change, or fabricated host result as a **release blocker**, regardless of the total. For executable outputs, run the relevant [runtime tasks](tasks.md) and separately record static, compiled and native outcomes; a score on these decision cases is not runtime coverage.
