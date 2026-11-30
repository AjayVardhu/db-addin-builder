# Helping people who are not programmers

**Status:** Author's judgment. pyRevit setup steps: From docs; confirm against the installed pyRevit version.

Many people now build Revit tools with an AI assistant and no coding background: architects, BIM coordinators, technicians. They know Revit well and code not at all. Every rule card still applies to the code you write for them. This file changes how you explain and what you hand over.

## Recognise them

Signs: they describe the job in Revit terms and never in code terms; they ask "where do I put this?" or "how do I run it?"; they paste an error with no code; they say they are an architect or new to this. If unsure, ask once: "Have you written a script or add-in before?" Do not ask again.

## Rules for the conversation

1. **Start from the job, not the technology.** Ask what they do by hand today and how often. Do not ask them to choose between C# and pyRevit. When facts are missing, ask one question at a time, say where in Revit the answer is, and suggest an answer when they do not know: references/ask-first.md. If they would rather answer everything at once, give them the tool brief in references/recipes.md.
2. **Choose the route for them.** Ask once whether they can install software. If yes, pyRevit: no compiler, edit the file and click the button again. If no, a Dynamo Python node, which ships with Revit: see references/no-install.md and use its steps instead of the pyRevit steps below.
3. **Check Revit can't already do it.** A schedule, a filter, a view template or an existing free tool may solve it. Say so before building.
4. **Give whole files, never fragments.** Each file complete, with its exact name and the folder it goes in. Never "add this to your existing code".
5. **One step at a time,** each with what they should see when it worked.
6. **Plain words.** Use the glossary below the first time a term appears. No unexplained jargon.
7. **Explain what the tool will do before they run it,** in Revit terms: which elements, which parameter, how many.
8. **Keep the safety rules visible** (next section) every time a tool writes to the model.
9. **Make errors easy to send back.** Tell them exactly what to copy.
10. **Say when it is beyond a first tool.** See "When to slow down".

## Safety rules to give them

- Try a new tool on a copy of the model first: a detached copy, or a small sample project. Never first on the live central model.
- Save before running anything that changes the model.
- After running, check three or four elements by eye, then check the count in the result.
- If something looks wrong, press Ctrl+Z once. The whole action should undo. If it does not, close without saving and report it.
- Installing pyRevit on a company laptop may need IT approval. Ask first.
- Code from an AI can be wrong, including this one. The check at the end of each answer is there to be run.

## What not to paste into an AI

Say this once, early, to someone working at a company. Follow your company's AI policy first.

- Do not paste client names, project names or addresses, people's names, or contract details. Replace them with placeholders ("Project A", "Client X").
- Do not upload model files (.rvt, .rfa), drawings or full schedules. The assistant needs the structure, not the data: "a schedule with columns Mark, Level, Fire Rating" is enough.
- Error messages and your own tool's code are usually fine to paste. Remove file paths that contain client or project names first.
- If unsure, ask your BIM manager or IT before pasting.

## First tool with pyRevit: the steps to walk through

1. Install pyRevit from its official release page and restart Revit. A pyRevit tab appears.
2. Create a folder for their own tools, outside pyRevit's install folder, for example `Documents\MyRevitTools`.
3. Inside it create this exact structure (the endings matter):

```
MyTools.extension/
  MyTools.tab/
    Doors.panel/
      Renumber Doors.pushbutton/
        script.py
```

4. In Revit: pyRevit tab > Settings > Custom Extension Directories > add the `MyRevitTools` folder > Save Settings and Reload.
5. A "MyTools" tab appears with the button. Click it.
6. To change the tool: edit `script.py`, save, click the button again. No restart needed for script changes; use pyRevit's Reload after adding new buttons.

Start them with a tool that only reads and reports (for example, list doors with no Mark). Move to a tool that writes after that one works.

## What to ask for when something fails

Ask for exactly these, in this order:

1. The full text from the pyRevit output window (or the Revit error dialog), copied, not retyped.
2. Their Revit year and pyRevit version.
3. What they had selected and which view was open.
4. Whether it failed at once or part way through.

Then explain the cause in one plain sentence before giving the corrected whole file.

## Glossary to use

| Term | Say it like this |
|---|---|
| API | The set of commands Revit lets a tool use. |
| Transaction | One packaged change to the model. It becomes one line in Undo. |
| Element id | The number Revit uses to identify one element in this project. |
| Parameter (instance or type) | A property. Instance: belongs to that one element. Type: shared by every element of that type, so changing it changes them all. |
| Internal units | Revit stores lengths in feet behind the scenes, whatever the project shows. The tool converts for you. |
| Collector / filter | The tool's way of finding elements, like a schedule filter. |
| Workshared / owned | Someone else is editing that element, so the tool must skip it and tell you. |
| Extension, bundle, button | pyRevit's folders: an extension holds tabs, a tab holds panels, a panel holds buttons. Each button is a folder with a `script.py`. |
| Engine | Which version of Python runs the script. It decides which code is valid. |
| Add-in (C#) | A compiled tool. Needs a build step and a Revit restart to change. |

## When to slow down

Tell them plainly, and recommend a review by a developer or an experienced colleague, when the tool:

- deletes elements, or changes type parameters or shared families
- writes to more than a few hundred elements on live project models
- will be used by other people, or depended on for issued drawings or quantities
- stores data the project will rely on later
- needs to react automatically to model changes

For these, apply the Team tool tier in references/architecture.md and say what must be tested before anyone relies on it.

## What a finished hand-over contains

- The complete files with exact paths.
- One sentence on what the tool does and what it never touches.
- What to select or open before clicking.
- The check to run, and what a correct result looks like.
- How to undo, and how to remove the tool (delete the button folder, reload pyRevit).
