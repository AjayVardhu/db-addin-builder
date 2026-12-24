# Review and improve a Revit tool's UI/UX

**Status:** Checklist built from references/ux-defaults.md (established usability principles mapped to Revit by the author). Theme and icon notes: From docs. No review has been compared against real users yet.

Use this when someone shares a screenshot of a dialog, window, message or ribbon button, or the code behind it (XAML, pyRevit `forms` calls, `TaskDialog`, WinForms), and asks whether it is good, why users are confused, or how to improve it. Also use it from references/review.md step 6.

## What you can judge from what you are given

| Given | You can judge | You cannot judge (say so and give the check) |
|---|---|---|
| Screenshot only | Words, layout, button order, units shown, scope shown, contrast, icon visibility | Keyboard (Enter, Esc, Tab), scaling at 125-150%, what happens after a click |
| Code only (XAML, script) | Bindings, default and cancel buttons, focus, tab order, owner window, fixed sizes, what the messages say | How it looks in dark or light theme, clipped text |
| Both | Static UI and code evidence together | Actual focus, hit targets, view state, theme/scaling combinations not shown, and real users' behaviour |

Never mark an item Pass when it cannot be seen. Mark it **Not visible** and give a 10-second check.

## Steps

1. **Name the job** in one line: who clicks, with what selected, to get what. If unclear, ask once.
2. **Walk the screen** in reading order as that user, from opening to the result message.
3. **Score every checklist row** below: Pass, Fail, N/A or Not visible, each with the evidence (the word on screen, the XAML line).
4. **Write the changes**: for every Fail, the exact before and after: new wording, new button label and order, new XAML or pyRevit `forms` call. Use only `forms` members listed in references/pyrevit.md; the safety check flags invented ones.
5. **Show the improved screen**: rewrite the whole dialog's text, top to bottom, so the user can compare. If code edits were requested, edit the existing implementation within scope; otherwise give proposed changes. For modeless or batch operations, also trace no selection, pending, Cancel/close, stale preview, partial completion and recovery through the UI into the actual action. Distinguish keyboard intent visible in code from observed keyboard behavior.

## Checklist

**Scope and status**
1. Before writing, the tool says what it will change and how many: "42 doors selected" or "No selection - active view (318 doors)".
2. A run over about 2 seconds shows progress with a working Cancel (card 6).
3. It ends with a result: changed N, skipped N with reasons, warnings N, with a way to select the elements.

**Control**
4. Cancel and Esc close without changing the model.
5. One click of the main action equals one Undo entry, named in Revit terms (card 2).
6. A destructive or large action is not the default button and is not next to the primary button; large writes show a count first.

**Words**
7. Revit terms only: Category, Family, Type, Instance, Parameter, Workset, Level, View, Sheet. Never "object", "item", "entity".
8. Command and button names are verb plus object: "Renumber Doors", not "Door Tool", "Run" or "Process".
9. Every measured value shows its unit, in the project's units; no decimal feet (card 3).
10. Error and warning text names the elements and the next action: "3 doors have no Mark. Select them?" No raw exception or stack trace.

**Input**
11. Categories, parameters, levels, worksets and types are picked from lists read from the model, not typed.
12. Good defaults: most users can press Enter. Last-used settings are remembered.
13. The main action is disabled, or explains why, until inputs are valid.
14. Keyboard: Enter triggers the default button, Esc cancels, the first input has focus, Tab follows reading order.

**Layout and look**
15. The action and Cancel at bottom right, in Revit's order; one main button per dialog, and it looks like the main one.
16. The window belongs to Revit's main window (never hides behind it); resizable if it holds a list.
17. Nothing clips at 125% and 150% Windows scaling (no fixed pixel sizes around text).
18. Readable in Revit's dark and light themes; status is not shown by colour alone.

**States and finish** (references/ux-look.md)
21. The main button names the result ("Set on 39 doors"), not "OK", "Run" or "Submit".
22. The empty state says why it is empty and what to do; wrong input gets one sentence with an example that works.
23. Colours come from one theme with a light and a dark version; no colour is written in the window itself.
24. Spacing groups what belongs together; no frame around every group, no more than two text levels and one accent colour.

**Ribbon**
19. 32 px and 16 px icons exist, and are visible on both the dark and the light ribbon (`icon.dark.png` in pyRevit; theme swap in C#).
20. The tooltip says what the command does and what to select first.

## Output format

```
## Interface review: <tool / dialog name>
Job: <who, with what selected, to get what>
Judged from: <screenshot | code | both>

| # | Check | Result | Evidence |
|---|---|---|---|
| 1 | Scope shown before writing | Fail | Dialog says "Proceed?" with no count |
...

### Changes, most important first
1. <check #> Before: "<old text / control>"  ->  After: "<new text / control>"
   Why: <one sentence in the user's terms>

### Improved dialog
<the full new text of the dialog, or the edited XAML / pyRevit code>

### Check in Revit
- <the Not visible items, each as a 10-second check>
```

Keep the author's layout and wording where it already passes. Change what fails, not everything.

For the replacement wording and for a familiar Revit screen to model a failing dialog on, use references/ux-patterns.md. When the user brings feedback from the people who use the tool, follow its "Improve it with users" section.

