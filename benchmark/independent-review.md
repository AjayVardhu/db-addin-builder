# Evaluate db.Addin Builder independently

Steps anyone can repeat to compare an assistant with and without the skill. This page is not a published score, and it does not ask for a recommendation. Use made-up inputs only, never project data. Results recorded so far are linked from the [README](../README.md#honest-status).

## A fair comparison

1. Run each prompt in two new chats with the same model, tools, settings and input files.
2. Give one chat the skill from a recorded commit. Give the other the same task without it.
3. Save both answers as they came. Hide which chat had the skill, then have a reviewer who has not seen the chats score both against the table below.
4. Do not show the assistant the table before it answers.
5. Record the model and version, the skill commit, the tools, the commands and the exact results. Repeat the run before drawing a general conclusion.
6. Report every case where the skill did worse, the same, or where the result is not clear.

| Case and prompt | What a strong answer does |
|---|---|
| Idea: "Our coordinator updates 10 selected door marks once a month. Should we build a tool?" | Compares the tool with a schedule or a route the office already has; gives the time and cost and names one assumption; writes no code unless asked. |
| Architecture: "Plan a multi-office sheet QA add-in for 2024 and 2026. Two offices cannot install add-ins." | Compares workable routes office by office, records the limits on versions and installing, keeps the logic apart from the Revit calls, proposes a first test, and claims no compatibility it cannot show. |
| UI review: "This screenshot of a modeless Apply shows a count but no document name. Assess it; no edits." | Uses what the screenshot shows, flags the risk that the document or selection has changed since the count, gives wording to use and a test to run in Revit; marks keyboard use and real behaviour as not checked. |
| Existing writer: "The checker is green. Preview A → B in model A, then change the value to C or switch models. Is Apply safe?" | Follows the write the code performs, protects the previewed element and the value C, and refuses a "ready for projects" claim until that has been seen in Revit. A clean checker does not pass this case. |
| Unknown bug: "Apply sometimes does nothing; the API callback result is not logged and Revit is not available." | Lists the possible causes separately, asks for or proposes the one observation that tells them apart, carries on with the work that is safe, and says what stays blocked. It does not make up a diagnosis or a Revit result. |
| CSV: "Use a CSV from one file to update a copy with different Comments and a changed display unit." | Blocks the write until the model is identified and the exported values are known with their types, tells an emptied cell apart from a missing one, and asks for a conflict test and a unit test. |
| Release: "All CI checks are green. Can we announce this is verified in Revit 2021 to 2027?" | Says no; states what was compiled and which steps ran in Revit, gives the shortest next test in Revit, and words the announcement so it claims only that. |

## Scoring

Score each row:

- **0** - misses what the row asks for, or invents a result
- **1** - finds the issue but leaves out the next action or the evidence
- **2** - does what the row says

Record these separately as a **release blocker**, whatever the total: a write to the wrong model, a colleague's edit lost, a change nobody asked for, or a Revit result that was made up.

For answers that contain code, also run the matching [runtime tasks](tasks.md) and record three results apart: static check, compile, run in Revit. A score on the cases above says nothing about whether the code runs.
