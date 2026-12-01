# -*- coding: utf-8 -*-
"""Doors to CSV: writes the doors to a CSV file for Excel. Changes nothing in the model."""
# Starter for references/data-exchange.md, paired with csv_import_script.py. Engine: IronPython 2.7
# (pyRevit default). Needs lib/dbcompat.py and lib/dbcsv.py (db_new_pyrevit.py puts both in the extension).
# For another category or other parameters, change CATEGORY and COLUMNS here and in the import script.

from pyrevit import revit, DB, forms, script
from Autodesk.Revit.Exceptions import InvalidOperationException

import dbcompat
import dbcsv

TOOL_TITLE = "Doors To CSV"
CATEGORY = DB.BuiltInCategory.OST_Doors
# Columns the user may edit in Excel: (header, BuiltInParameter). The import script uses the same list.
COLUMNS = [
    ("Mark", DB.BuiltInParameter.ALL_MODEL_MARK),
    ("Comments", DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS),
    ("Sill Height", DB.BuiltInParameter.INSTANCE_SILL_HEIGHT_PARAM),
]
EXPORTED = " (exported, do not edit)"   # the value at export: the import writes a cell only if the model still holds it

doc = revit.doc
output = script.get_output()


def model_name(document):
    """Which model the file came from. A copy of a model keeps the same UniqueIds, so the import checks this.
    Workshared and cloud models are named by their central or cloud path, so a colleague's export matches."""
    return dbcompat.model_key(document)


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
headers = [header_for(name, dbcompat.find_param(first, key)) for name, key in COLUMNS]
header = ["UniqueId", "ElementId (read only)", "Level (read only)"] + headers
header += [name + EXPORTED for name, key in COLUMNS] + ["Model (read only)"]
rows = [header]
source = model_name(doc)
for door in doors:
    values = [cell_text(dbcompat.find_param(door, key)) for name, key in COLUMNS]
    rows.append([door.UniqueId, dbcompat.id_value(door.Id), levels.get(door.LevelId, "")]
                + values + values + [source])

path = forms.save_file(file_ext="csv", default_name="Doors")
if not path:
    script.exit()

try:
    dbcsv.write_csv(path, rows)
except (IOError, OSError):
    forms.alert("The file could not be written. If it is open in Excel, close it and run again. "
                "If the folder is read-only, choose another place.", title=TOOL_TITLE, exitscript=True)

output.print_md("## {}".format(TOOL_TITLE))
output.print_md("**Exported:** {} door(s) from the {}  |  Model unchanged".format(len(doors), scope))
output.print_md("File: `{}`".format(path))
output.print_md("Edit only the Mark, Comments and Sill Height columns. Leave the UniqueId, the "
                "'exported' columns and the Model column as they are. "
                "Save from Excel as **CSV UTF-8 (Comma delimited)**.")
