# Quick build: a common pyRevit tool from one page

**Status:** From docs and the pyRevit source. The engine `lib/dbjob.py` and its window are used outside Revit on every push: real WPF in IronPython 2.7.12, and the whole run against a stand-in for Revit. Not yet run in Revit by this project.

Most Revit tools are the same tool: take many items, work out one new value for each, show it, write it. `dbjob.run` is that tool. You write three short functions (`old`, `plan`, `write`), about 30 lines. **For such a job this page is enough: open no other card and do not read or rewrite the files in `lib/`.**

1. `python scripts/db_new_pyrevit.py --out <folder> --button "<Name>" --kind job --tooltip "<one sentence>"`
2. Replace the job part of the generated `script.py` with the nearest example below, changed for the request.
3. `python scripts/db_check.py <folder>`, then give the user the install steps the generator printed and the check at the end of this page.

## What the engine already does

Tick list, labelled inputs that remember the last value, a preview that follows every key press, a button that counts ("Rename 12 views"), light and dark. It leaves out elements in groups, secondary design options, demolished or nested ones, and elements a colleague owns or has changed in central, each with a reason. It borrows in one call, shows progress with Cancel, makes one Undo step, undoes a refused item alone, collects Revit's warnings, counts only what Revit kept, and lists the skipped items with a button to select them. Do not add any of this to the script.

## The call

`dbjob.run(title, items, plan, write, ...)`

| Argument | Meaning |
|---|---|
| `items` | Elements, or the rows of a list when the tool creates something |
| `plan(items, values)` | Gets the items that can be edited. Returns one entry for each, in order: the new text, `None` (no change) or `dbjob.Skip("reason")`. Reads only: it runs on every key press, so collect from the model before `run`, not in here. `raise dbjob.Problem("Type a whole number.")` for an input that makes no sense |
| `write(item, new)` | Changes or creates one thing. Return what `Parameter.Set` returns, or the new element. An exception skips this item only |
| `old(item)` | The value now, as text. Leave out when creating |
| `name(item)` | What the preview calls it. Default: name and id |
| `inputs` | `dbjob.Text(key, label, default)`, `dbjob.Check(key, label, default)`, `dbjob.Choice(key, label, [(text, value), ...])`; `values[key]` in `plan` |
| `choose` | A question: opens the tick list first. `detail(item)` is its second column. What is selected in Revit starts ticked |
| `unique`, `everyone` | For a rename: the group in which names must differ, and all elements that share the rule. Finds clashes and allows swapped names |
| `noun`, `plural`, `verb`, `done` | The words: "door", "families", "Rename", "Renamed" |
| `traps=False` | Also change elements in groups, options, demolished or nested ones |
| `note` | A line for the end of the result |

To choose elements in the model: `elements, scope = dbui.choose_scope(TITLE, category=DB.BuiltInCategory.OST_Doors, noun="door")` returns the selection, or lets the user choose picked, active view or whole model. `None` means the user backed out: `script.exit()`.

## Rename things (views; the same shape for sheets, types, materials)

```python
import re

from pyrevit import revit, DB

import dbjob

NOT_VIEWS = ("DrawingSheet", "ProjectBrowser", "SystemBrowser", "Internal", "Undefined")


def is_view(v):
    if v.IsTemplate or str(v.ViewType) in NOT_VIEWS:
        return False
    return not (isinstance(v, DB.ViewSchedule) and (v.IsTitleblockRevisionSchedule or v.IsInternalKeynoteSchedule))


def plan(items, values):
    flags = re.UNICODE if values["case"] else re.UNICODE | re.IGNORECASE
    find = re.compile(re.escape(values["find"]), flags) if values["find"] else None
    result = []
    for v in items:
        new = find.sub(lambda _m: values["replace"], v.Name) if find else v.Name
        if values["prefix"] and not new.startswith(values["prefix"]):
            new = values["prefix"] + new
        result.append(None if new == v.Name else dbjob.valid_name(new) or new)
    return result


def write(v, new):
    v.Name = new


views = sorted((v for v in DB.FilteredElementCollector(revit.doc).OfClass(DB.View) if is_view(v)),
               key=lambda v: (str(v.ViewType), v.Name))
dbjob.run("Rename Views", views, plan, write, old=lambda v: v.Name, name=lambda v: v.Name, noun="view",
          verb="Rename", done="Renamed", choose="Which views do you want to rename?",
          detail=lambda v: str(v.ViewType), unique=lambda v: str(v.ViewType), everyone=views,
          inputs=[dbjob.Text("find", "Find"), dbjob.Text("replace", "Replace with"),
                  dbjob.Text("prefix", "Prefix (optional)"), dbjob.Check("case", "Match case", True)])
```

`dbjob.valid_name` asks Revit (`NamingUtils.IsValidName`) for empty names and forbidden characters; `{3D}` is such a name. Two views of the same type cannot share a name; a plan and a ceiling plan can.

## Number things (doors without a Mark; the same shape for rooms, grids, sheets)

```python
import re

from pyrevit import revit, DB, forms, script

import dbjob
import dbui

TITLE = "Number Doors"
DOORS = DB.BuiltInCategory.OST_Doors
MARK = DB.BuiltInParameter.ALL_MODEL_MARK
doc = revit.doc


def old(door):
    param = door.get_Parameter(MARK)
    return (param.AsString() or u"") if param else u""


def order(door):                                    # lowest level first, then left to right
    level, box = doc.GetElement(door.LevelId), door.get_BoundingBox(None)
    return (level.Elevation if level else 0.0, round(box.Min.X, 2) if box else 0.0, box.Min.Y if box else 0.0)


def plan(items, values):
    if not values["start"].strip().isdigit():
        raise dbjob.Problem("Type a whole number to start from.")
    number, digits, result = int(values["start"]), len(values["start"].strip()), []
    pattern = re.compile(re.escape(values["prefix"]) + r"0*(\d+)", re.IGNORECASE)
    used = set(int(m.group(1)) for m in (pattern.match(mark) for mark in marks) if m)     # D-101A takes 101
    if used and not values["gaps"]:
        number = max(number, max(used) + 1)
    for _door in items:
        while number in used:
            number += 1
        result.append(u"{}{}".format(values["prefix"], str(number).zfill(digits)))
        number += 1
    return result


def write(door, new):
    return door.get_Parameter(MARK).Set(new)


doors, _scope = dbui.choose_scope(TITLE, category=DOORS, noun="door")
if doors is None:
    script.exit()
everything = DB.FilteredElementCollector(doc).OfCategory(DOORS).WhereElementIsNotElementType()
marks = [old(d) for d in everything]                # numbers used anywhere in the model, whatever the scope
empty = sorted((d for d in doors if d.get_Parameter(MARK) and not old(d).strip()), key=order)
if not empty:
    forms.alert("Every door here already has a Mark.", title=TITLE, exitscript=True)
dbjob.run(TITLE, empty, plan, write, old=old, noun="door", verb="Number", done="Numbered",
          note="In a workshared model, Synchronize now so that others see these numbers." if doc.IsWorkshared else "",
          inputs=[dbjob.Text("prefix", "Prefix", "D-"), dbjob.Text("start", "Start at", "101"),
                  dbjob.Check("gaps", "Fill gaps in the numbers", False)])
```

Tell the user: run Reload Latest first, because a number a colleague has not synchronized yet cannot be seen. A gap can be the number of a deleted door on an issued drawing, so gaps stay closed unless ticked. Linked models are not numbered.

## Create things from an Excel list (sheets; the same shape for levels, views, rooms)

```python
from pyrevit import revit, DB, forms, script

import dbjob
import dbxl

TITLE = "Sheets from Excel"
doc = revit.doc

path = forms.pick_file(files_filter="Excel or CSV|*.xlsx;*.xlsm;*.xls;*.csv", title="Choose the sheet list")
if not path:
    script.exit()
try:
    rows = dbxl.read_table(path, {"number": ["Sheet Number", "Number"], "name": ["Sheet Name", "Name"]})
except ValueError as error:
    forms.alert(str(error), title=TITLE, exitscript=True)

sheets = DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet)
used = set(s.SheetNumber.lower() for s in sheets)       # placeholder sheets hold a number too
blocks = DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_TitleBlocks).WhereElementIsElementType()
title_blocks = sorted((u"{}: {}".format(b.FamilyName, DB.Element.Name.GetValue(b)), b.Id) for b in blocks)
if not title_blocks:
    forms.alert("Load a title block family first.", title=TITLE, exitscript=True)
chosen = {}


def plan(items, values):
    chosen["block"] = values["block"]
    seen, result = set(), []
    for row in items:
        number, name = row["number"], row["name"]
        if row.problem or not number or not name:
            result.append(dbjob.Skip(row.problem or "The number or the name is empty"))
        elif number.lower() in used:
            result.append(dbjob.Skip("This number is already in the model"))
        elif number.lower() in seen:
            result.append(dbjob.Skip("This number is in the list twice"))
        else:
            result.append(dbjob.valid_name(number) or dbjob.valid_name(name) or u"{} - {}".format(number, name))
        seen.add(number.lower())
    return result


def write(row, _new):
    sheet = DB.ViewSheet.Create(doc, chosen["block"])
    sheet.SheetNumber = row["number"]                   # raises when the number is taken: the sheet is undone
    sheet.Name = row["name"]
    return sheet


dbjob.run(TITLE, rows, plan, write, name=lambda row: u"Row {}".format(row.line), noun="sheet",
          verb="Create", done="Created", inputs=[dbjob.Choice("block", "Title block", title_blocks)])
```

Tell the user: the headings are Sheet Number and Sheet Name; format the number column as Text, because Excel stores `001` in a number cell as 1; hidden rows are read too; sheets that exist are never changed.

## Set or copy a parameter

`old` and `write` as in the numbering example, with the target parameter; `plan` returns the text from an input, or from another parameter: `source.AsString()` for text, `source.AsValueString()` for a value as the project shows it. For Revit's own parameters use `BuiltInParameter`; for project parameters `dbcompat.find_param(element, "Fire Rating")`. Return `dbjob.Skip("Has no 'Fire Rating'")` when it is missing and `dbjob.Skip("Read-only")` when `param.IsReadOnly`. A number or length target needs card 3 (`references/units.md`): text goes in with `param.SetValueString(new)`.

## Only report (nothing is written)

Generate with `--kind read` and end with one window; `dbresult.show` groups the reasons and lets the user select the elements.

```python
rows = [dbresult.Row(u"{} [{}]".format(e.Name, dbcompat.id_value(e.Id)), "Mark is empty", value=e.Id) for e in found]
ids = dbresult.show(TITLE, "12 of 340 doors need attention.", rows, noun="door", note="The model was not changed.")
if ids:
    revit.get_selection().set_to(ids)
```

`Row(name, reason, value)`: what it is, what is wrong, and the id to select (leave `value` out for a count). For Revit's own warnings: `doc.GetWarnings()`, then `w.GetDescriptionText()` and `w.GetFailingElements()`.

## When this page is not enough

Moving or placing geometry, views on sheets, exports, deleting, a window that stays open, C#: go back to the table in SKILL.md and open the card for that part only.

## Verify (3 minutes, on a copy of a model)

1. Choose two items. The preview shows the right new values, and the button counts them.
2. Run it. The result says 2, and one Ctrl+Z brings both old values back.
3. Run it again with an item that must be refused (a name that exists, `{3D}`, a grouped door). It is listed with a reason and the others are changed.
