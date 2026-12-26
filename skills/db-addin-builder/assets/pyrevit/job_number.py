# -*- coding: utf-8 -*-
"""__TOOLTIP__"""
# db.Addin Builder job starter. Engine: IronPython 2.7 (pyRevit default). lib/dbjob.py does the rest: tick list,
# preview, borrowing, progress with Cancel, one Undo step, warnings, result.
# For rooms, grids or sheets: change the category, the parameter, order() and the words.
import re

from pyrevit import revit, DB, forms, script

import dbjob
import dbui

TITLE = "__TITLE__"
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
    """One new Mark per door, in order. Only read here: it runs on every key press."""
    if not values["start"].strip().isdigit():
        raise dbjob.Problem("Type a whole number to start from.")
    number, digits, result = int(values["start"]), len(values["start"].strip()), []
    pattern = re.compile(re.escape(values["prefix"]) + r"0*(\d+)", re.IGNORECASE)
    used = set(int(m.group(1)) for m in (pattern.match(mark.strip()) for mark in marks) if m)     # D-101A takes 101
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


doors, scope = dbui.choose_scope(TITLE, category=DOORS, noun="door")
if doors is None:
    script.exit()
if not doors:
    forms.alert("There are no doors in the {}.".format(scope), title=TITLE, exitscript=True)
everything = DB.FilteredElementCollector(doc).OfCategory(DOORS).WhereElementIsNotElementType()
marks = [old(d) for d in everything]                # numbers used anywhere in the model, whatever the scope
empty = sorted((d for d in doors if d.get_Parameter(MARK) and not old(d).strip()), key=order)
if not empty:
    forms.alert("Every door here already has a Mark.", title=TITLE, exitscript=True)
dbjob.run(TITLE, empty, plan, write, old=old, noun="door", verb="Number", done="Numbered",
          note="In a workshared model, Synchronize now. Numbers that others have not synchronized yet cannot be seen." if doc.IsWorkshared else "",
          inputs=[dbjob.Text("prefix", "Prefix", "D-"), dbjob.Text("start", "Start at", "101"),
                  dbjob.Check("gaps", "Fill gaps in the numbers", False)])
