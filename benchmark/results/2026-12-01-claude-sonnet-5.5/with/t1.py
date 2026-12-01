# -*- coding: utf-8 -*-
"""Small Rooms To CSV: saves number, name and area of every room under 5 m2 to a CSV on the Desktop.
Read only: the model is never changed."""
# Engine: IronPython 2.7 (pyRevit default), Revit 2022+ (UnitTypeId/ForgeTypeId API).
# Assumptions (no one to ask):
#   - Scope: rooms in the selection if any rooms are selected, otherwise all rooms in the active model
#     (linked models are not read).
#   - The 5 m2 limit is a fixed real-world value, so the area is always reported in m2, whatever the
#     project's area unit is.
#   - Rooms that are not placed or not enclosed have area 0; they are skipped and counted, not listed
#     as "small".
#   - The file is Desktop\Small_Rooms_<model name>.csv, UTF-8 with the mark Excel needs.
# Where the script goes: MyTools.extension/MyTools.tab/QA.panel/Small Rooms.pushbutton/script.py

import os
import re
import csv
import codecs

from System import Environment
from pyrevit import revit, DB, forms, script

TOOL_TITLE = "Small Rooms To CSV"
LIMIT_M2 = 5.0                      # rooms with an area under this are exported

doc = revit.doc
output = script.get_output()


def find_param(element, builtin):
    """Revit translates parameter names, so use the BuiltInParameter (never the name)."""
    return element.get_Parameter(builtin)


def text_of(param):
    if param is None:
        return ""
    return param.AsString() or ""


def save_csv(path, rows):
    """UTF-8 with BOM so Excel shows accents; closed by 'with' (IronPython does not close on its own)."""
    with codecs.open(path, "w", encoding="utf-8-sig") as handle:
        csv.writer(handle, lineterminator="\r\n").writerows(rows)


def safe_name(text):
    return re.sub(r'[\\/:*?"<>|]', "_", text).strip() or "model"


# ---- 1. Collect the rooms (selection first, otherwise whole model) -----------------------------
room_cat_id = DB.ElementId(DB.BuiltInCategory.OST_Rooms)
selected_rooms = [el for el in revit.get_selection().elements
                  if el.Category is not None and el.Category.Id == room_cat_id]
if selected_rooms:
    rooms, scope = selected_rooms, "selection"
else:
    rooms = list(DB.FilteredElementCollector(doc)
                 .OfCategory(DB.BuiltInCategory.OST_Rooms)
                 .WhereElementIsNotElementType())
    scope = "whole model"

if not rooms:
    forms.alert("There are no rooms in the {}.".format(scope), title=TOOL_TITLE, exitscript=True)

# ---- 2. Filter: area under 5 m2 (limit converted by Revit, not by a typed-in factor) ----------
limit_internal = DB.UnitUtils.ConvertToInternalUnits(LIMIT_M2, DB.UnitTypeId.SquareMeters)

small, not_placed = [], []
for room in rooms:
    area = room.Area                          # internal units (square feet); 0 when unplaced / unenclosed
    if area <= 0:
        not_placed.append(room)
        continue
    if area < limit_internal:
        small.append(room)

small.sort(key=lambda r: (text_of(find_param(r, DB.BuiltInParameter.ROOM_NUMBER)),
                          text_of(find_param(r, DB.BuiltInParameter.ROOM_NAME))))

# ---- 3. Report and write ------------------------------------------------------------------------
output.print_md("## {}".format(TOOL_TITLE))
output.print_md("**Checked:** {} room(s) ({})  |  **Under {} m2:** {}  |  **Skipped (not placed / not enclosed):** {}".format(
    len(rooms), scope, LIMIT_M2, len(small), len(not_placed)))

if not small:
    forms.alert("No placed room is smaller than {} m2.\nNo file was written.".format(LIMIT_M2),
                title=TOOL_TITLE)
    script.exit()

rows = [["Number", "Name", "Area (m2)"]]
table = []
for room in small:
    number = text_of(find_param(room, DB.BuiltInParameter.ROOM_NUMBER))
    name = text_of(find_param(room, DB.BuiltInParameter.ROOM_NAME))
    area_m2 = DB.UnitUtils.ConvertFromInternalUnits(room.Area, DB.UnitTypeId.SquareMeters)
    area_text = "{:.2f}".format(area_m2)
    rows.append([number, name, area_text])
    table.append([output.linkify(room.Id), number, name, area_text])

desktop = Environment.GetFolderPath(Environment.SpecialFolder.Desktop)
path = os.path.join(desktop, "Small_Rooms_{}.csv".format(safe_name(doc.Title)))

try:
    save_csv(path, rows)
except (IOError, OSError):
    forms.alert("The file could not be written to:\n{}\n\nIf it is open in Excel, close it and run again."
                .format(path), title=TOOL_TITLE, exitscript=True)

output.print_table(table_data=table, columns=["Room", "Number", "Name", "Area (m2)"],
                   title="Rooms under {} m2".format(LIMIT_M2))
output.print_md("Saved {} room(s) to `{}`".format(len(small), path))
if not_placed:
    output.print_md("*{} room(s) have no area (not placed or not enclosed) and were left out.*".format(
        len(not_placed)))
