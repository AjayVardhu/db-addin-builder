# Ask first: the facts to know before a plan or code

**Status:** A way of working, not a test result. The places where a user finds each answer: Revit's own menus from docs; the pyRevit About window read in the pyRevit 6.5.5 source.

A wrong guess about the Revit year, the engine or the scope produces code that looks right and fails in Revit. A user who is not a programmer cannot see the guess. So before planning or building a tool, get the facts below. Ask, do not invent.

## How to ask

1. **Read first.** Take every answer you can from what the user already gave: the message, the code, a `.csproj`, `.addin`, `bundle.yaml`, the first line of `script.py`, a screenshot, an error text. Never ask for something you were given.
2. **One question per message.** Wait for the answer before the next question. Start with the question whose answer changes the most.
3. **Make it easy to answer.** Use plain words. Offer the choices. Say where to look in Revit. Example: "Which Revit year do you use? It is in the title bar of the Revit window, for example Autodesk Revit 2024."
4. **If the user does not know, suggest.** Give the suggested answer from the table, say why in a few words, and ask "Shall I go with that?". A suggestion the user accepts is a decision. A suggestion the user did not answer is an assumption.
5. **Stop asking when the rest would not change the work.** A small request needs one or two questions. A new tool for an office needs most of them. Never ask more than the table holds before showing something useful.
6. **Show the target line, then build.** Before the plan or the code, write one short block of what is known and what is assumed (format below). Mark every assumption with the word "assumed".
7. **Never fill a gap silently.** If a fact is missing and the user is not there to ask, pick the suggested answer, mark it "assumed", and keep any write to the model limited to the selection until it is confirmed.

Do not ask at all when the user brings an error to fix, code to review, or a one-line change: do that job with what is there, and ask only for the one fact the fix depends on.

## The questions, in order

Ask only the rows you cannot answer from what you have. Skip rows that cannot change this task.

| # | Ask | Why it changes the work | Where the user finds the answer | If they do not know, suggest |
|---|---|---|---|---|
| 1 | What should happen, from the click to the result, and on which elements? | Decides everything else. | They describe the job as they do it by hand today. | Offer the nearest job from references/recipes.md and ask if it fits. |
| 2 | Which Revit year, or years? | API members, the .NET runtime and the Dynamo engine differ by year. | The title bar of the Revit window, or Help (the ? button) > About Autodesk Revit. | The year they have open now, only that year. Add other years later. |
| 3 | Can you install software, and is pyRevit already there? | Chooses pyRevit, a Dynamo Python node, or C#. | A "pyRevit" tab on the Revit ribbon means it is installed. | pyRevit if they can install it. If not, the no-install route: references/no-install.md. C# only when they ask for it or the tool is for many people. |
| 4 | Which pyRevit version and Python engine? (pyRevit route only) | Valid Python and available `forms` members depend on it: references/tool-versions.md. | pyRevit tab > About shows both. Or run the one-line check on the tool versions page. | IronPython 2.7, the default engine in every pyRevit release line. Code written for it runs in the most places. |
| 5 | Does the tool change the model, or only list things? About how many elements? | Read-only tools need far less. Large counts need progress and Cancel. | They know the job. | Start read-only: a list of what would change. Add the write after they have seen the list. |
| 6 | Which elements: the selection, the active view, or the whole model? | The most common way a tool changes the wrong things. | They know the job. | The current selection. With nothing selected, the tool asks (the starters do this). |
| 7 | Does the user type or choose something each time (a value, a parameter, a level)? Do they need it open while they work, or all day beside the model? | Decides no window, a simple prompt, a dialog, a floating window (card 1) or a docked panel (card 15). | They know the job. Offer the examples: a dialog like Purge Unused; a floating window like Find and Replace; a docked panel like Properties. | No window for a first version: fixed values at the top of the script. Then a modal dialog. A docked panel only for a tool kept open all day. |
| 8 | Is the model workshared? Are linked models, groups or design options part of the job? | Elements owned by others must be skipped; links and groups behave differently: references/model-traps.md. | They know whether several people work in the same model through a central model. | Treat the model as workshared. The check costs nothing when it is not. |
| 9 | Who will run it: only you, or other people too? | Decides how much structure, install and settings work is needed: references/architecture.md. | They know. | Only them, for now. |
| 10 | What must never happen? | Becomes a guard in the code. | They know the project. | Never write outside the chosen scope, and never without a confirmation that shows the count. |

For any tool that places, moves or arranges views on sheets, ask also: "Does the office line views up across sheets, with a guide grid or fixed positions for plans, keys and notes?" If yes, the tool follows those positions instead of packing views wherever they fit, and the guide grid is read from the sheet, not redrawn (references/views-and-sheets.md).

For a C# add-in, ask also which Visual Studio or .NET SDK is installed when the tool must build for Revit 2025 or newer (references/tool-versions.md).

If the user would rather answer everything at once, give them the tool brief in references/recipes.md instead.

## The target line

Write this before the plan or the code, and again when a fact changes:

```
Target: Revit 2024 | pyRevit 6.5.4, IronPython 2.7 | writes to about 200 doors | selection | no window
Assumed: model is workshared (not confirmed); only you will run it (not confirmed)
To check in Revit: <the Verify step that matters for this target, from the card and references/tool-versions.md>
```

Keep it to three lines. If the last line is empty, leave it out.

## When the answer is beyond these pages

If the user's Revit year, pyRevit version or engine is not in references/version-matrix.md or references/tool-versions.md, or the job is one of the lighter areas in section 7 of SKILL.md:

1. Do not present a guess as a fact. Check the official Autodesk or pyRevit documentation, or the pyRevit source for that release, before naming an API member.
2. Where it differs from a page here, follow the documentation, correct the code and say what you changed in one sentence (section 7 of SKILL.md).
3. Write the careful version first: read-only, the selection only, one undo step.
4. Give the user the check to run on a copy of the model, and what to send back.
