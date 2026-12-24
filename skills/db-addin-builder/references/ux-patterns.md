# UI/UX patterns: start from what the user already uses

**Status:** The method and the screens are the author's judgment. The Revit dialogs named in the table are described from Autodesk's Revit help (Print, Purge Unused, Transfer Project Standards, Review Warnings); check the one you copy in the user's Revit year. The `--kind window` starter: ran outside Revit with stand-ins and the safety check; **not run in Revit yet** (test T1w in revit-tests/TEST-SESSION.md). The C# scope dialog: Compiles 2021-2027; not run in Revit. No screen here has been tried with real users.

references/ux-defaults.md says what a good Revit interface must do. This page says how to get there without inventing a layout: copy a screen the user already knows, then improve it with their feedback. Use it whenever you design, plan or build a dialog, window or message.

## The method

1. **Name the nearest screen the user already knows.** Look first in Revit itself, then in Windows, then in Excel, then in an add-in the office already uses. Say it in one line: "This works like Revit's View/Sheet Set dialog."
2. **Copy its layout, words and button order.** Do not copy artwork, icons, logos or sentences from someone else's product. A convention (a checklist with Check All and Check None) is free to use; another product's look is not.
3. **Write down what is different** in this tool, and make only that part new.
4. **Show the screen as text first** (the mock-ups below) and let the user react before any code is written. Changing words costs nothing at this stage.
5. **Build it from a starter**, not from an empty file.
6. **Try it with two or three real users and change it.** See "Improve it with users" at the end. Do not ask for more feedback before a first version exists; people react to a screen, not to a description.

## Which known screen fits which job

| The job in your tool | A screen the user already knows | What to copy from it |
|---|---|---|
| Tick several things in a list: sheets, views, categories, types, families | Print > Selected Views/Sheets (the View/Sheet Set dialog); Purge Unused; Transfer Project Standards (Select Items To Copy) | A list with check boxes, **Check All** and **Check None** buttons beside it, OK and Cancel. A way to save a named set when the user will pick the same things again. |
| Decide what happens to things that already exist | Transfer Project Standards > Duplicate Types | Offer the choices as buttons that name the result (**Overwrite**, **New Only**, **Cancel**), not Yes and No. |
| Show problems found in the model | Manage > Review Warnings | Group by the kind of problem, expand a group to its elements, a **Show** action that finds the element in a view, and **Export** to a file for the team. |
| Set one value on many elements | The Properties palette | The parameter name on the left, the value on the right, in the project's units. Use the parameter's own name as the label. |
| Find or hand over one element | Manage > Select by ID, IDs of Selection | Give element ids as text the user can copy, and select the elements on request. |
| A run that takes time | Revit's own progress on the status bar, with Cancel | A count that moves and a Cancel that stops soon. Card 6 (references/progress-cancel.md). |
| Edit many values in rows and columns | A Revit schedule, or Excel | Do not build a grid editor. Export to Excel and import back: references/data-exchange.md. |
| A setting chosen once and rarely changed | Revit's Options dialog | Keep it out of the daily dialog; put it behind a separate Settings button. |

If nothing fits, use the plain Windows shape: what will happen at the top, the inputs, then OK and Cancel at the bottom right.

## Four screens most tools need

Use these as the text to show the user in step 4. Change the nouns to the user's own (doors, ducts, sheets).

**1. Nothing is selected** (never choose the scope silently)

```
Nothing is selected. Work on:
  > Pick elements now
  > Active view (318 doors)
  > Whole model (1,240 doors)
                                  [Cancel]
```

**2. The options dialog** (only when the tool needs input)

```
Set Fire Rating                                   [x]
Set 'Fire Rating' on 42 doors from the selection.

New value
[ 60 min                                          ]

Will change: 39.  Will skip: 3.
2 - Owned by another user
1 - Already '60 min'

  Element               Now           After
+-------------------------------------------------+
| Door [348211]         30 min        60 min      |
| Door [348212]         (empty)       60 min      |
+-------------------------------------------------+
One Ctrl+Z undoes it.    [Set on 39 doors] [Cancel]
```

The main button says what it will do and is the default (Enter). Cancel and Esc close and change nothing. The button is off while nothing would change, and the empty list says why. The last value is remembered.

**3. The confirmation** (only for a large or hard-to-reverse change; a small change needs none)

```
Change Mark on 1,240 doors in the whole model?
One Ctrl+Z will undo all of it.
                        [Change 1,240 doors] [Cancel]
```

**4. The result** (every tool that writes)

```
Changed: 39   Skipped: 3   Scope: selection
  2 skipped: Owned by another user
  1 skipped: Already '60 min'
One Ctrl+Z undoes this whole change.
[Select the skipped elements]              [Close]
```

## Where these already exist as code

Do not rewrite them. In C#, `owner` is `commandData.Application.MainWindowHandle`.

| Screen | pyRevit | C# |
|---|---|---|
| 1. Scope question | `dbui.choose_scope(title, category=None, noun="element")` in `lib/dbui.py` | `Tools.Targets(uidoc, title, out scope, category, noun)` in the starter's `Tools.cs` |
| 2. Options dialog | `python scripts/db_new_pyrevit.py --out <folder> --button "<Name>" --kind window` creates `script.py` and `ui.xaml`, with the theme in `lib/` | Build it like the starter's `ModelessCommand.cs` window, shown with `ShowDialog()` from inside `Execute` so that it is modal and needs no external event; `Theme.Apply(this)` gives it the look |
| A searchable tick list (sheets, views, types, families) | `dbpick.choose(title, rows, verb="Place", noun="view")` in `lib/dbpick.py`: search, Check all and Check none for what is shown, Space for several rows, a reason on rows that cannot be chosen, and a button that counts ("Place 12 views"). Returns the chosen values, or `None` on Cancel | `PickList.Choose(owner, title, rows, "Place", "view")` in `Screens.cs`: the same window. Returns the ticked rows, or `null` on Cancel |
| Progress with Cancel | `dbprogress.run(title, items, work, noun="door")` in `lib/dbprogress.py`: `True` when all was done, `False` on Cancel, so roll back (card 6) | `Progress.Run(owner, title, items, work, "door")` in `Screens.cs` |
| 3. Confirmation | `forms.alert(..., yes=True, no=True)` as in `write_script.py` | `TaskDialog` as in `WriteCommand.cs` |
| 4. Result | `dbresult.show(title, headline, rows, noun="door", note="One Ctrl+Z undoes this whole change.")` in `lib/dbresult.py`: reasons grouped, a list that can be copied to Excel, and a button that returns what to select. Or `output.print_table` with `output.linkify` when the user wants links in pyRevit's output window | `Results.Show(owner, title, headline, rows, "door")` in `Screens.cs`, or the plain `Tools.Report(title, headline, skipped)` |
| Remembered values | `dbui.Settings("<tool name>")`, a small file per user in `%APPDATA%\MyRevitTools` | A per-user file under `%APPDATA%`: references/architecture.md A5 |

Keep a dialog **modal** (Revit waits while it is open) unless the user must work in Revit while it stays open. A modal dialog writes after it closes, inside the command, and needs none of card 1. A window that stays open needs all of card 1 (references/threading.md). A tool the user keeps beside the model all day, across projects, belongs in a docked panel like Properties: references/docked-panels.md (card 15), with the same words and defaults as a dialog and the model's name always on show.

## Words to use

| Instead of | Write |
|---|---|
| "Are you sure?" | "Change Mark on 1,240 doors?" |
| "Done." / "Success!" | "Changed: 39. Skipped: 3." |
| "Error: Object reference not set..." | "3 doors have no Fire Rating parameter. Nothing was changed for them. Select them?" |
| "Invalid input" | "Type a length, for example 1500 or 1.5 m." |
| "Process", "Run", "Execute", "Submit" | The verb and the Revit noun: "Renumber Doors", "Create Sheets" |
| "Yes" / "No" on a risky question | Buttons that say what happens: "Delete 12 sheets" / "Cancel" |
| "Failed" with nothing else | What was kept: "Nothing was changed." or "Changed 200 of 1,240, then stopped. One Ctrl+Z undoes the 200." |
| "items", "objects", "entities" | The category in the user's words: doors, ducts, sheets, views |

## Your own window in Revit's themes, and for every user

- **Write no colour in a window.** The starters' theme gives light and dark from one file and follows Revit: references/ux-look.md. A dark background with default black text, or a white list in a dark window, is the usual fault of a hand-styled window.
- Revit does not recolour an add-in's window for you. Open it in both themes before sharing (test T1w records this).
- No fixed heights or widths around text; use `MinWidth`, `Padding` and `SizeToContent`. Fixed sizes clip at 125% and 150% Windows scaling.
- Tie each label to its input (`Target` on a `Label`, with an access key such as `_New value:`), and give a list a name (`AutomationProperties.Name`), so the keyboard and a screen reader work.
- Never show a state by colour alone. Add the word: "Skipped", "Read-only".
- A window that holds a list can be resized, and the list grows with it.

## Improve it with users

One round takes ten minutes with one user. Three users are enough to find the main problems.

1. Give them a real job in their words ("set the fire rating on these doors"), not instructions. Do not explain the screen.
2. Watch. Write down: where they stopped, what they read twice, what they clicked first, any word they asked about.
3. Ask three questions afterwards: What did you expect to happen when you clicked OK? What would you check before trusting the result? Which Revit screen did this remind you of?
4. Change the words first, then the order, then the layout. Most problems are words.
5. Run references/ux-review.md on the new version, and try it with one user who has not seen it.

When the user of this skill reports what their colleagues said, treat it as evidence: change the screen to match it even where it differs from a default on this page, unless it would break a safety rule (scope shown before writing, Cancel changes nothing, one Undo step, a result at the end).

## Verify (5 minutes)

1. Say which known screen the dialog follows. A colleague who has not seen the tool can name it too.
2. Open it with nothing selected: it asks what to work on and shows counts.
3. Enter runs the default button, Esc closes with no change, Tab moves in reading order.
4. Open it in Revit's dark and light theme (2024 and later) and at 150% scaling: every word is readable and nothing is cut off.
5. The result names how many changed and how many were skipped, and why.
