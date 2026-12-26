# Quick build: change a job starter

**Status:** From docs and the pyRevit source. The starters and `lib/dbjob.py` run on every push outside Revit: the window in real WPF with IronPython 2.7.12, and each starter as generated against a stand-in for Revit that rolls back.

Read this page only when a job starter (`--kind rename`, `number`, `sheets`, `set`, `report`) needs a change its own script does not explain. For a request the starter already fits, the script the generator prints is enough.

## What the engine does, so the script must not

Tick list, inputs that remember the last value, a preview on every key press, a button that counts ("Rename 12 views"), light and dark. It leaves out elements in groups, secondary design options, demolished or nested ones, and elements a colleague owns or has changed in central, each with a reason. It borrows in one call, shows progress with Cancel, makes one Undo step, undoes a refused item alone, collects Revit's warnings, counts only what Revit kept, and lists the skipped items with a button to select them.

## `dbjob.run(title, items, plan, write, ...)`

| Argument | Meaning |
|---|---|
| `items` | Elements, or the rows of a list when the tool creates something |
| `plan(items, values)` | Gets the items that can be edited. Returns one entry for each, in order: the new text, `None` (no change) or `dbjob.Skip("reason")`. It runs on every key press, so collect from the model before `run`. `raise dbjob.Problem("Type a whole number.")` for an input that makes no sense |
| `write(item, new)` | Changes or creates one thing. Return what `Parameter.Set` returns, or the new element. An exception skips this item only |
| `old(item)` | The value now, as text. Leave out when creating |
| `name(item)` | What the preview calls it. Default: name and id |
| `inputs` | `dbjob.Text(key, label, default)`, `dbjob.Check(key, label, default)`, `dbjob.Choice(key, label, [(text, value), ...])`; read as `values[key]` in `plan`. A `Choice` starts on its first option, later on the last one used |
| `choose`, `detail` | `choose` is a question: it opens the tick list first. `detail(item)` is the second column. What is selected in Revit starts ticked |
| `unique`, `everyone` | For a rename: the group in which names must differ (a view's type), and all elements that share the rule |
| `noun`, `plural`, `verb`, `done` | The words: "door", "families", "Rename", "Renamed" |
| `traps=False` | Also change elements in groups, options, demolished or nested ones |
| `in_groups=True` | Also change elements in groups, with the other traps kept. For a parameter that is set to vary by group instance |
| `together=True` | When one item cannot be changed, none is. For a sequence of numbers |
| `note` | A line for the end of the result |

`dbui.choose_scope(TITLE, category=DB.BuiltInCategory.OST_Doors, noun="door")` (or a list of categories for "all doors and windows") returns `(elements, words)`: the selection, or what the user chooses (picked, active view, whole model). `None` means the user backed out; an empty list means nothing of that kind is there.

## Common changes

- **Copy a parameter into another:** in `plan`, return `source.AsString()` for text or `source.AsValueString()` for a value as the project shows it.
- **Project parameters:** `dbcompat.find_param(element, "Fire Rating")`. Return `dbjob.Skip("Has no 'Fire Rating'")` when it is missing, `dbjob.Skip("Read-only")` when `param.IsReadOnly`.
- **A number or length target:** `write` returns `param.SetValueString(new)`, which reads the text in the project's units (card 3, `references/units.md`).
- **The room of a door or window:** `door.get_ToRoom(phase)` and `door.get_FromRoom(phase)`, one of the phases in `doc.Phases`; `door.ToRoom` uses the last phase, where there may be no rooms. Both are `None` outside, and the call raises when the door does not exist in that phase. Revit sets To and From from how the family was built, and a user can swap them in a schedule. Rooms in a linked model are not found.
- **Names:** read with `dbcompat.name_of(element)`; `.Name` fails in IronPython on types and rooms. On a room it gives name and number together ("Office 1.01"); for the name alone use `dbcompat.room_name(room)`. `dbjob.valid_name(new)` returns a Skip for an empty name or a character Revit forbids (`{3D}` has two), otherwise `None`. Two views of the same type cannot share a name.
- **Levels from a list:** `level = DB.Level.Create(doc, feet)`, then `level.Name` and `level.Elevation = feet`: `Elevation` is the height shown on the level head, counted from the project or the shared origin as the level type's Elevation Base says, so setting it makes the head read what the list says. Ask whether the list holds heights from zero or floor to floor; with nobody to ask, take heights from zero and say so. A new level has no plan: `DB.ViewPlan.Create(doc, floor_plan_type_id, level.Id)`, with a `DB.ViewFamilyType` whose `ViewFamily` is `DB.ViewFamily.FloorPlan`. Its name must be free too: compare with the names of the floor plans in the model before `run`, and skip the row.
- **A number in a stated unit:** `DB.UnitUtils.ConvertToInternalUnits(float(text), DB.UnitTypeId.Millimeters)`; `raise dbjob.Problem` or Skip when `float` fails.
- **Lists:** `dbxl.read_table(path, {"key": ["Heading", "Other heading"]})`. A heading matches when it is equal without regard to case and spaces, in the first 20 rows. `row["key"]` is text (3200, not 3200.0), `row.line` the row in Excel, `row.problem` why it cannot be trusted. Tell the user: format number columns as Text, because Excel stores `001` as 1 and `1.10` as 1.1; hidden rows are read too. pyRevit 4.8 to 7.2 ships xlrd 1.1.0, which reads .xlsx.
- **Numbers in workshared models:** a number a colleague has not synchronized cannot be seen. Tell the user to run Reload Latest first and to synchronize after. A gap can be the number of a deleted door on an issued drawing, so gaps stay open unless the user ticks the box.

## Views on a sheet: `--kind place`

The script holds the choices: which kinds, the order, the gap and the layout. A layout is a function `(sizes, area, obstacles, gap)` that returns `(left, bottom)` or `None` for each size, in feet of sheet space; `dbsheet.arrange` makes rows. The user drags the free area because a title block's outline includes its title strip. For a tool that changes scales or works on many sheets, open `references/views-and-sheets.md`.

## Reports: `dbreport.show(title, checks)`

A check is `(title, column names, function)`. The function returns rows of text or numbers, with an `ElementId`, a list of them or `None` last; `(number, rows)` when the number found is not the number of rows. Common ones: in-place families are `DB.Family` with `IsInPlace` (link the placed `DB.FamilyInstance` ids: a family itself cannot be shown); CAD files are `DB.ImportInstance`, imported when not `IsLinked`; empty parameters come from a category collector with `WhereElementIsNotElementType()`. A view that is not on a sheet is not always unused: say so.

## The same in C#: `new Job<T>(title, items) { ... }.Run(commandData)`

`RenameCommand.cs` in the C# starter is a complete example. The properties are the arguments above: `Plan`, `Write`, `Old`, `Name`, `Inputs`, `Choose`, `Detail`, `Unique`, `Everyone`, `Noun`, `Plural`, `Verb`, `Done`, `Traps`, `InGroups`, `AllOrNothing`, `Note`. `NumberCommand.cs` is the second example (renumber sheets, all or nothing). `OrderBy(s => s.SheetNumber, NaturalOrder.Instance)` puts A-2 before A-10. `Plan = (items, values) => ...` returns `Entry.Change(text)`, `Entry.Same` or `Entry.Skip(reason)` for each item; `values.Text(key)`, `values.On(key)`, `values.Choice(key)`; `throw new ProblemException("Type a whole number.")` for a bad input. `Write` returns false when Revit refused. `JobRules.BadName(text)` is the name check, `Tools.Targets(...)` the scope question. Inputs are `TextInput`, `CheckInput` and `ChoiceInput`.

## Verify (3 minutes, on a copy of a model)

1. Choose two items. The preview shows the right new values, and the button counts them.
2. Run it. The result says 2, and one Ctrl+Z brings both old values back.
3. Include an item that must be refused (a name that exists, `{3D}`, a grouped door). It is listed with a reason and the others are changed.
