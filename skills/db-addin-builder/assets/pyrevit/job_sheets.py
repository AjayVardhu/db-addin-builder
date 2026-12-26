# -*- coding: utf-8 -*-
"""__TOOLTIP__"""
# db.Addin Builder job starter. Engine: IronPython 2.7 (pyRevit default). lib/dbjob.py does the rest: tick list,
# preview, borrowing, progress with Cancel, one Undo step, warnings, result.
# For levels, views or rooms: change the headings, the values in use, and write().
from pyrevit import revit, DB, forms, script

import dbcompat
import dbjob
import dbxl

TITLE = "__TITLE__"
doc = revit.doc

sheets = DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet)
used = set(s.SheetNumber.lower() for s in sheets)       # placeholder sheets hold a number too
blocks = DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_TitleBlocks).WhereElementIsElementType()
title_blocks = sorted([(u"{}: {}".format(b.FamilyName, dbcompat.name_of(b)), b.Id) for b in blocks],
                      key=lambda pair: pair[0])
if not title_blocks:
    forms.alert("Load a title block family first.", title=TITLE, exitscript=True)
path = forms.pick_file(files_filter="Excel or CSV|*.xlsx;*.xlsm;*.xls;*.csv", title="Choose the sheet list")
if not path:
    script.exit()
try:
    rows = dbxl.read_table(path, {"number": ["Sheet Number", "Number"], "name": ["Sheet Name", "Name"]})
except ValueError as error:
    forms.alert(str(error), title=TITLE, exitscript=True)
if not rows:
    forms.alert("The list has headings but no rows.", title=TITLE, exitscript=True)

chosen = {}


def plan(items, values):
    """One entry per row: what will be created, or a Skip with the reason. Only read here."""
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
            bad = dbjob.valid_name(number) or dbjob.valid_name(name)
            result.append(bad or u"{} - {}".format(number, name))
            if not bad:
                seen.add(number.lower())
    return result


def write(row, _new):
    sheet = DB.ViewSheet.Create(doc, chosen["block"])
    sheet.SheetNumber = row["number"]                   # raises when the number is taken: the sheet is undone
    sheet.Name = row["name"]
    return sheet


dbjob.run(TITLE, rows, plan, write, name=lambda row: u"Row {}".format(row.line), noun="sheet",
          verb="Create", done="Created", inputs=[dbjob.Choice("block", "Title block", title_blocks)])
