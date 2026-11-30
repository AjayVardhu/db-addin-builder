# Review a Revit tool

**Status:** Process and format are the author's design. The severity scale is mapped to the rule cards; each card carries its own evidence level.

Use this when someone asks to review, audit or check an existing tool, add-in, script or pull request, or before a tool goes to other people. The output is one report in the format below. Do not rewrite the code unless asked; give exact fixes instead.

## Steps

1. **Collect the facts.** Revit years it must run in, engine or runtime (C# .NET 4.8 or 8, pyRevit IronPython or CPython, Dynamo), who uses it and on how many machines. Read them from the project before asking.
2. **Size it.** Script, team tool or product (references/architecture.md step 1). Apply only the checks for that size.
3. **Run the safety check on the whole folder:** `python scripts/db_check.py <folder>`. Without code execution, read the code against references/safety-check.md and say so in the report.
4. **Read the entry points**, then every file the check flagged: each command, each window's button handlers, startup code and event handlers.
5. **Trace each affected write path**, even with a clean check: launch or preview, queued UI work if any, final document and element identity, changed values, transaction result, and what one Ctrl+Z restores. Walk one representative job for each distinct path. State whether the command targets an approved snapshot or the live selection and verify it does not silently switch models or broaden scope. For a whole-model scope, check what the collector really returns against references/model-traps.md (groups, links, design options, demolished elements, type parameters).
   - Immediately before the write, recheck the approved model, targets and relevant current values. If preview proposes A → B but the live value became C, preserve C and report the conflict unless a separately approved policy applies. Check that changing or closing the model does not retarget a queued command.
   - Check rejected Apply, cancellation, no-op, partial failure and Undo against the declared commit policy. Run host checks on disposable models only; distinguish source review, fixture test, compilation and observed in-Revit evidence.
6. **Check the interface** with references/ux-review.md if the tool has a dialog, window or messages.
7. **Write the report.**

## Severity, by harm to the user and the model

| Severity | Means | Examples |
|---|---|---|
| **Critical** | Can damage the model, change the wrong elements or project, crash Revit, or tell the user something changed when it did not. | API call from a modeless button handler (card 1); a cached `Document` used after the user switched projects (A3); a result report counted before `Commit` returned `Committed` (card 2); a pyRevit `with revit.Transaction(...)` followed by a success message; a spreadsheet import that matches rows to elements by their position in the file (references/data-exchange.md). |
| **High** | The user cannot trust or reverse the result, or it breaks in a Revit year it claims to support. | Several Undo entries for one click (card 2); internal feet shown or typed (card 3); one owned element rolls back the whole change in a workshared model (card 5); `IntegerValue` in a tool that claims 2026 (card 7). |
| **Medium** | Slow, confusing or silent, but the model is safe. | No progress or Cancel on a long run (card 6); warnings left for Revit to show 400 times (card 4); Esc during a pick ends in an error (card 9); every element in the model collected, or a search or `Regenerate` inside a loop (card 10); vague errors; no count before a large write. |
| **Low** | Maintainability and polish. | Naming, duplication, missing tooltip, logic not separated from the API in a small script. |

Rank by severity, then by how many users hit it. A finding the safety check reports as ERROR is at least High.

## Report format

```
## Review: <tool name>

Reviewed: <files or commit>, <size: script / team tool / product>
Runs in: <Revit years>, <engine/runtime>
Safety check: <N errors, N warnings, N notes> (run / read by hand)
Verdict: <Do not use yet | Try on a test model only | Ready for the tested scope> - <the evidence, and its limits>

### Findings
1. [Critical] <title in Revit terms>
   Where: <file>:<line>
   Evidence: <the line or the check rule id>
   Why it matters: <one sentence, what the user sees or loses>
   Fix: <the exact change, smallest that works>
   Card: <references/....md>
   Check in Revit: <setup> -> <action> -> <expected result>
2. ...

### Keep
- <up to three things done right that a fix must not break>

### Not checked
- <what was not run, which Revit years have no evidence, what needs a workshared model>
```

Verdict rules: any open Critical or High finding on a path the user will run gives "Do not use yet". If the evidence is only reading, the safety check, tests outside Revit or a build, the best verdict is "Try on a test model only", with what to check first. "Ready for the tested scope" needs the important behaviour seen in Revit for that scope (year, model type, element count) and a way to undo. A review with no findings is not a test in Revit.

## Rules

- Every finding names a line and quotes evidence. No finding from general impressions.
- Fix text is the exact change: the line to add, remove or replace. Keep the author's naming and structure.
- Show at most ten findings in full. Group the rest by card in one line each.
- Say what the review could not see: years without `Ran in Revit` evidence, worksharing without a central model, behaviour that needs a real run.
- Review the tool the user has, not the tool you would have written. Do not suggest a rewrite or a framework change unless a Critical finding cannot be fixed otherwise.
