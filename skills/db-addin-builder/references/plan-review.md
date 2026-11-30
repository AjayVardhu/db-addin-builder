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
   - The nearest common job and its trap (references/recipes.md), and which model traps apply when the scope is the whole model: groups, links, design options, phases, type parameters (references/model-traps.md).
5. **Risks and the first test.** The two or three things most likely to go wrong in Revit for this tool, and the smallest test that would show them on a test model.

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
1. <risk> - <how the design avoids it>

### First test in Revit
<setup on a test model> -> <action> -> <expected result>

### Open questions (at most two)
- <only questions whose answer changes the design>
```

## Rules

- A plan review is short. If it runs over a page, the tool is too big for one step: propose the first useful slice.
- Recommend "Use what exists" when it honestly fits; it is a good outcome, not a failure.
- When reviewing a plan another AI wrote, check it against the cards: a plan that writes from a modeless window without an external event, keeps documents in static fields, or reports before the commit is a Critical finding in the plan, not a detail for later.
