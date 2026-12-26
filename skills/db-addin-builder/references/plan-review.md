# Review a plan or idea before building

**Status:** Process and format are the author's design. Cards it routes to carry their own evidence levels.

Use this when someone has an idea ("a tool that renumbers doors"), a description of a tool, or a plan or spec written by them or another AI, and wants to know whether to build it and how. The output is one short report in the format below. Do not write code at this stage unless asked.

## Steps

1. **The job today.** Ask, or read from what they wrote: what they do by hand now, how often, how long it takes, and who does it. One real example beats a general description.
2. **Does Revit or the office already do it?** Check before building. Common overlooked routes: editing values directly in a schedule, view filters and view templates, Select All Instances, Tag All Not Tagged, global parameters, a Dynamo Player script the office already has, a pyRevit tool already installed. Say "check whether" when unsure; never claim a feature exists without knowing.
3. **Decide:** Build, Narrow, Use what exists or test feasibility first. Estimate monthly effort saved from frequency × time saved per run, minus checking and exception handling; mark assumptions rather than promising ROI. Compare build, rollout and maintenance effort and risk (workshared models, large edits, issued sheets). If an uncertain API capability or office constraint could reverse the choice, test it on a synthetic model before investing in the UI.
4. **Shape it**, only if Build or Narrow:
   - Size: script, team tool or product (references/architecture.md step 1).
   - Route: pyRevit, C# add-in, Dynamo or no-install (references/no-install.md), from what the user can install and maintain.
   - Revit years, lowest to highest.
   - Read only or writes; to roughly how many elements.
   - One real run from click to result: what is selected, what the tool asks, what it shows before writing, what it changes, what it reports, what one Ctrl+Z does (references/ux-defaults.md).
   - The cards that will apply (SKILL.md section 2).
   - The nearest common job and its trap (references/recipes.md), and which model traps apply when the scope is the whole model: groups, links, design options, phases, type parameters, issued sheets (references/model-traps.md).
   - **What does a second run do?** Run twice on the same input, the tool gives the same result and changes nothing the second time. If it cannot (numbering that continues, a layout that shifts), the plan says what the second run does on purpose. Make this the second test.
   - **What is fixed and what is movable?** Every element the tool looks at is either an input it may change or an obstacle it must keep clear of, never both. The plan names the rule that decides it. Suggest Revit's own Pinned flag as the signal for "fixed" (card 11): users already know it, and it is visible in the model.
   - **On a live project:** what happens to issued sheets (card 11) and how a run is undone after Synchronize with Central, when Ctrl+Z no longer reaches it (card 2, "Beyond Undo").
5. **Risks and the first test.** The two or three things most likely to go wrong in Revit for this tool, and the smallest test that would show them on a test model.
6. **Probe the prototype**, when the plan comes with code that runs without Revit (a layout, matching or numbering algorithm, with or without tests). Run its tests, then probe the edges the tests usually miss: zero, negative and NaN sizes, ties (two items of the same size or score), several failures at once, the boundary sizes (an item exactly as large as the space, one larger, an empty space), an empty input and a very large one. Report what each probe returned. A crash or a silent wrong answer is a finding; a probe you could not run is listed as such.

## Report format

```
## Plan review: <tool name, verb + object>

Decision: <Build | Narrow | Use what exists | Feasibility test first> - <why, including the assumption most likely to change the decision>
The job today: <who, how often, how long, one real example>
Already possible: <what to check in Revit or the office first, or "none found">

### Shape (if Build or Narrow)
Size: <script | team tool | product>   Route: <pyRevit | C# | Dynamo | no-install>   Revit: <years>
Writes: <no | yes, about N elements>
One run: <selected> -> <tool asks> -> <tool shows before writing> -> <change> -> <result> -> <one Ctrl+Z>
Cards: <list>

### Risks
1. [<evidence>] <risk> - <how the design avoids it>

### First test in Revit
<setup on a test model> -> <action> -> <expected result>

### Open questions (at most two)
- <only questions whose answer changes the design>
```

Mark every finding with where it came from, so the reader knows how much weight it carries:

- `[skill: <page>]` - a rule on a page of this skill, named (`[skill: views-and-sheets]`). Say the page's status when it matters.
- `[probe]` - you ran something: the prototype's tests, an edge-case probe, the safety check. Say what ran.
- `[general knowledge]` - your own knowledge of Revit or software, not on a page here. Check it against the documentation for the target year before the user builds on it (references/scope.md).

## Two formats

- **One page (default).** The format above. A plan review that runs over a page means the tool is too big for one step: propose the first useful slice.
- **Full audit, when the user asks for a thorough review.** The one-page report first, unchanged, then an "Audit" section: every finding ranked as in references/review.md (Critical, High, Medium, Low) with its evidence label, the results of every probe from step 6, and the optional lens pass in references/verify-and-resume.md. The decision stays in the first line of the one-page part.

## Rules

- A plan review is short unless the user asked for the full audit.
- Recommend "Use what exists" when it fits; it is a good outcome, not a failure.
- When reviewing a plan another AI wrote, check it against the cards: a plan that writes from a modeless window without an external event, keeps documents in static fields, or reports before the commit is a Critical finding in the plan, not a detail for later.
