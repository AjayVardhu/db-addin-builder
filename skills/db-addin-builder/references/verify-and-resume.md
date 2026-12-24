# When stuck: cross-check, continue, hand over

**Status:** A way of working, not a test result. Following it does not mean a tool, a model or an assistant was tested independently.

Use this when the work stops on something new: an error no card or decoder entry explains, a fix that did not work, a Revit or pyRevit fact you are not sure of, or two sources that disagree. Also use it for a large plan, a second opinion, or a handover to another person or assistant. For a small task, just give the one check that matters.

## The loop

1. **Write down exactly where it stopped.** The step that failed, what should have happened, what happened instead, the Revit year and build, the engine (IronPython, CPython, .NET version) and the command or commit. Use the full error text. Find the first point where the behaviour left the intent, not only the last error shown.
2. **Cross-check before changing anything.** Look the fact up for the exact Revit year: Autodesk's API documentation, the pyRevit source or documentation, the project's own `.csproj`, `.addin` or `bundle.yaml`. Do not answer from memory when the year or the engine matters. If sources disagree, say which one you trust and why.
3. **Name two causes, then test.** The likeliest cause and the best other one. Pick the smallest test whose result tells them apart: a one-line print, a read-only button, a tiny model with three doors. Run it if you can; otherwise give the user the exact steps and what to send back. Never repeat an attempt that already failed without changing something.
4. **Ask a specialist for a specific question**, if one is available: a Revit API reference skill, a pyRevit authoring skill, a WPF expert, a fresh reviewer. Send only what is needed and allowed (no client data). Check the answer against these cards and against what Revit actually did. A second skill running in the same assistant is a second source, not an independent review; say so.
5. **Keep going with what is safe.** Continue the parts that do not depend on the answer (the read-only report, the dialog wording, the tests). Keep any write to the model, any change to more elements, and any rollout switched off until the doubt is settled. Never mark an unrun test as passed, never loosen the pass condition to get past it, and never work around a permission.
6. **Record the restart point** with the report below, so the user, another assistant or you in a new chat can carry on without starting over. After a fix, run the same check again plus one nearby case that could have broken.

## Handover or review report

```
## Status: <tool>, <commit or file>, <date>

Job: <what the user wants to happen, from click to result>
Runs in: <Revit year and build>, <engine or runtime>

Done and checked: <item> - <how it was checked: read, safety check, test outside Revit, build, ran in Revit (year)>
Blocked: <item> - <the open question> - <what is switched off until it is answered>
Not checked yet: <cases, Revit years, model types>

Two likeliest causes (if something fails): <cause A> / <cause B>
Next check: <setup> -> <action> -> <expected result> -> <what to send back>
How to undo: <Ctrl+Z, backup, or what to restore>
```

## For a second opinion

A second reviewer should be free to disagree. Ask it for counterexamples and checks someone can repeat, not for agreement. Give it the code and the evidence, not your conclusion. Keep "read", "safety check", "test outside Revit", "build" and "ran in Revit" apart in every answer; they are different levels of proof.

For a review of a tool that writes, walk one real job from click to result and include: nothing selected, Cancel or Esc, a failure part way, switching to another model while a window is open, and a value someone else changed after the preview (the preview offered A to B, the value is now C: the tool keeps C and reports it, unless the user agreed to another rule).

## Optional lens pass (one reviewer, four questions)

For a plan or a tool that matters (a team tool, a live project, a full audit in references/plan-review.md), read it once more through each lens below. One reviewer does all four in one pass; this is not four separate reviews. Give each lens at most three findings, with the evidence label from references/plan-review.md, and say "nothing found" when there is nothing.

1. **Simplicity.** What can leave the first version without losing the job? Settings nobody asked for, modes for rare cases, a window where fixed values would do. Name what to cut and what to keep.
2. **Debuggability.** When a user reports a bad result, can it be replayed on a test model from what the tool recorded (references/architecture.md A5, run record)? If not, what is missing: the inputs, the settings, the versions.
3. **Live-project safety.** Issued sheets (card 11), elements owned by other users (card 5), how a run is undone after Synchronize with Central (card 2, "Beyond Undo"), and what a second run does.
4. **Inventive.** Which trade-off does the plan accept as unavoidable? Ask whether a Revit feature removes it instead of code: pinned elements as the fixed set, guide grids or fixed positions for alignment across sheets, family subcategories or view filters for what to show, a view template for the scale.
