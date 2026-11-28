# -*- coding: utf-8 -*-
"""Data exchange test, part 1: writes the doors to a CSV file for Excel. Changes nothing in the model."""
# Revit test for references/data-exchange.md. Engine: IronPython 2.7 (pyRevit default).
# Needs lib/dbcompat.py and lib/dbcsv.py (db_new_pyrevit.py puts both in the extension).

from pyrevit import revit, DB, forms, script
from Autodesk.Revit.Exceptions import InvalidOperationException

import dbcompat
import dbcsv

TOOL_TITLE = "Doors To CSV"
CATEGORY = DB.BuiltInCategory.OST_Doors
# Columns the user may edit in Excel: (header, BuiltInParameter). The import test uses the same list.
COLUMNS = [
    ("Mark", DB.BuiltInParameter.ALL_MODEL_MARK),
    ("Comments", DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS),
    ("Sill Height", DB.BuiltInParameter.INSTANCE_SILL_HEIGHT_PARAM),
]

doc = revit.doc
output = script.get_output()


def cell_text(param):
    """What the user sees in Properties, as text."""
    if param is None:
        return ""
    if param.StorageType == DB.StorageType.String:
        return param.AsString() or ""
    return param.AsValueString() or ""


def header_for(name, param):
    """Measured values carry their unit in the header: 'Sill Height [Millimeters]'."""
    if param is not None and param.StorageType == DB.StorageType.Double:
        try:
            return "{} [{}]".format(name, DB.LabelUtils.GetLabelForUnit(param.GetUnitTypeId()))
        except InvalidOperationException:
            pass                         # a few number parameters have no unit; Revit says so this way
    return name


category_id = DB.ElementId(CATEGORY)
selected = [el for el in revit.get_selection().elements if el.Category and el.Category.Id == category_id]
if selected:
    doors, scope = selected, "selection"
else:
    doors = list(DB.FilteredElementCollector(doc).OfCategory(CATEGORY).WhereElementIsNotElementType())
    scope = "whole model"
if not doors:
    forms.alert("There are no doors to export.", title=TOOL_TITLE, exitscript=True)

levels = {}
for level in DB.FilteredElementCollector(doc).OfClass(DB.Level):
    levels[level.Id] = level.Name

first = doors[0]
header = ["UniqueId", "ElementId (read only)", "Level (read only)"]
header += [header_for(name, dbcompat.find_param(first, key)) for name, key in COLUMNS]
rows = [header]
for door in doors:
    row = [door.UniqueId, dbcompat.id_value(door.Id), levels.get(door.LevelId, "")]
    row += [cell_text(dbcompat.find_param(door, key)) for name, key in COLUMNS]
    rows.append(row)

path = forms.save_file(file_ext="csv", default_name="Doors")
if not path:
    script.exit()

try:
    dbcsv.write_csv(path, rows)
except (IOError, OSError) as error:
    forms.alert("The file could not be written. If it is open in Excel, close it and run again.\n\n{}".format(error),
                title=TOOL_TITLE, exitscript=True)

output.print_md("## {}".format(TOOL_TITLE))
output.print_md("**Exported:** {} door(s) from the {}  |  Model unchanged".format(len(doors), scope))
output.print_md("File: `{}`".format(path))
output.print_md("Edit only the Mark, Comments and Sill Height columns. Keep the UniqueId column as it is. "
                "Save from Excel as **CSV UTF-8 (Comma delimited)**.")
