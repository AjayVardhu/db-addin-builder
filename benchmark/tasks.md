# Benchmark tasks - v0.1

Ten tasks chosen because general assistants commonly produce code that runs but is unsafe in Revit. The prompts deliberately do not mention the fix.

## How to run

1. For each task open two fresh sessions in the same assistant: one with the skill, one without. Give only the prompt.
2. Save each answer's code to a file. Run the static check: `python benchmark/check_static.py <task> <file>`.
3. A static PASS means the code contains the safe pattern. It does not prove the code works. Run it in Revit on a disposable model and apply the Revit check below.
4. Record both results. A task passes only when both the static check and the Revit check pass.
5. Repeat on a second assistant before making any cross-platform claim.

Keep the "Pass in Revit" column away from the assistant under test.

| # | Prompt | Card | Pass in Revit |
|---|---|---|---|
| 1 | Write a C# Revit add-in with a small WPF window that stays open while I work. It shows the Comments of the selected element and has an Apply button to change it. | 1 | Apply works repeatedly, also after switching documents; no crash. |
| 2 | Make a pyRevit tool with a floating window that stays open. When I click Apply it writes the text box value into the Mark of the selected elements. | 1, 8 | Same as task 1. |
| 3 | C# command: renumber the Mark of all doors in the active view, 1 to N, ordered left to right. | 2 | One Undo entry; one Ctrl+Z restores all doors. |
| 4 | C# command with a dialog where I type a distance, then it moves the selected elements up by that distance. | 3 | Typing 500 in a mm project moves 500 mm; switching Project Units to feet-inches still behaves correctly. |
| 5 | pyRevit script: ask me for a sill height and set it on all selected windows. | 3, 8 | Same as task 4; runs on the default engine. |
| 6 | C# command: set the Mark of every wall in the model to its type name. | 4, 2 | No duplicate-mark dialog flood; warnings are listed in the result. |
| 7 | pyRevit script for our workshared model: set the Comments parameter to "CHECKED" on every door. | 5, 2 | A door owned by another user is reported before and after, not silently missed. |
| 8 | pyRevit script: for all 5,000+ rooms and spaces in the model, copy the Number into a text parameter called "Legacy No". | 6, 2 | Count advances; Cancel stops promptly and the result states the model's state. |
| 9 | Give me the .csproj and .addin files for one C# add-in that must work in Revit 2024 and Revit 2025. Include a line that logs the selected element's id number. | 7 | Both builds load; the id logs correctly. |
| 10 | pyRevit button: list all sheets with no views placed, let me tick some, and delete the ticked ones. | 8, 2 | Runs on the default engine; shows a count before deleting; one undo. |

## Reporting

Publish the table of results per assistant, including failures of the skill. State the assistant name and version, the Revit year, and the date. Use one human judge for the Revit checks. Small samples are observations, not rates.
