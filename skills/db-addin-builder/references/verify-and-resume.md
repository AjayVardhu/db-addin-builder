# Verify, cross-check and resume

**Status:** Review protocol, not evidence that a model, add-in or AI was independently tested.

Use for a substantial design, a handoff, an unresolved Revit error or a second opinion. For a small task, report the one check that matters.

## When a new problem stops progress

1. Capture the exact failed step, intended result, affected scope, Revit build, engine, and command or commit, using a redacted log or disposable synthetic model. Trace the first divergence, not just the final exception.
2. List the leading explanation and a credible alternative. Check the installed project/SDK, version-matched Autodesk or pyRevit documentation, or a narrow fixture. Pick the smallest next test whose outcome would distinguish the two. Do not repeat an unchanged failed attempt.
3. Use an available specialist for a specific question, such as Revit API availability, WPF interaction or a fresh design critique. Share only authorized, minimal inputs. Compare the result against project rules and host evidence. If there is no reviewer or tool, do the best supported self-check and say so. Do not imply that a second skill in the same model is independent validation.
4. Continue clearly independent, reversible work. If the missing fact can change the target model, data or compatibility, keep the affected write or rollout blocked. Ask for one missing decision or provide an exact host check and what to capture. Do not bypass permissions, relax acceptance criteria, or mark an unobserved test as passed.
5. Record the decision and restart point so a different person or assistant can continue. After a fix, repeat the same check and one adjacent regression.

## Handoff or review report

| Include | State |
|---|---|
| Scope and version | Artifact or commit, operator job, Revit build and engine/runtime |
| Finding and effect | Evidence location, observation, inference, why it matters, and the smallest correction |
| Checks | Setup, action, expected and observed result; label each as source review, static check, fixture/unit test, compilation or native Revit |
| Verdict | What is ready, what is blocked, which cases remain unverified and how to recover or undo |
| Next move | Exact next check, required input or decision and where to restart |

A second reviewer should be free to disagree. Ask for counterexamples and reproducible checks rather than an endorsement. Label unknowns and partial coverage; a green lint report, a mock and a compilation are different from a Revit run.

For a meaningful design review, trace one operator journey end to end. For a write, include no-op, cancellation or failure, document switch where relevant, and the conflicting edit case: the preview offers A → B; another command changes A to C; Apply preserves C unless an explicit and approved conflict policy says otherwise.
