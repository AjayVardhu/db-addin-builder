# -*- coding: utf-8 -*-
"""pyRevit script: export rooms with area under 5 m2 to a CSV on the desktop.

Assumptions:
- Runs under pyRevit (IronPython 2.7 or CPython 3); code is compatible with both.
- Unplaced / unenclosed rooms (Area == 0) are skipped, since they have no real area.
- Revit stores area in square feet internally; converted to m2 via UnitUtils.
- Output file: <Desktop>/rooms_under_5m2.csv, UTF-8 with BOM so Excel reads it well.
"""
import os
import io
import csv
import sys

from Autodesk.Revit.DB import (
    FilteredElementCollector,
    BuiltInCategory,
    BuiltInParameter,
    SpatialElement,
)
from pyrevit import forms, script

doc = __revit__.ActiveUIDocument.Document

AREA_LIMIT_M2 = 5.0
SQFT_TO_M2 = 0.09290304  # fallback factor


def sqft_to_m2(value):
    """Convert internal area (sq ft) to m2, handling old and new Revit APIs."""
    try:
        from Autodesk.Revit.DB import UnitUtils, UnitTypeId
        return UnitUtils.ConvertFromInternalUnits(value, UnitTypeId.SquareMeters)
    except Exception:
        pass
    try:
        from Autodesk.Revit.DB import UnitUtils, DisplayUnitType
        return UnitUtils.ConvertFromInternalUnits(value, DisplayUnitType.DUT_SQUARE_METERS)
    except Exception:
        return value * SQFT_TO_M2


def get_param_string(element, bip):
    p = element.get_Parameter(bip)
    if p is None:
        return ""
    return p.AsString() or ""


rooms = (FilteredElementCollector(doc)
         .OfCategory(BuiltInCategory.OST_Rooms)
         .WhereElementIsNotElementType()
         .ToElements())

rows = []
for room in rooms:
    if room.Area <= 0:  # not placed or not enclosed
        continue
    area_m2 = sqft_to_m2(room.Area)
    if area_m2 < AREA_LIMIT_M2:
        number = get_param_string(room, BuiltInParameter.ROOM_NUMBER)
        name = get_param_string(room, BuiltInParameter.ROOM_NAME)
        rows.append((number, name, round(area_m2, 2)))

rows.sort(key=lambda r: r[0])

output = script.get_output()

if not rows:
    forms.alert("No rooms found with an area under {} m2.".format(AREA_LIMIT_M2))
    sys.exit()

desktop = os.path.join(os.path.expanduser("~"), "Desktop")
if not os.path.isdir(desktop):
    # Assumption: fall back to the user profile folder if no Desktop exists
    desktop = os.path.expanduser("~")
path = os.path.join(desktop, "rooms_under_5m2.csv")

try:
    if sys.version_info[0] >= 3:
        with io.open(path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(["Number", "Name", "Area_m2"])
            writer.writerows(rows)
    else:
        with open(path, "wb") as f:
            f.write(u"﻿".encode("utf-8"))
            writer = csv.writer(f)
            writer.writerow(["Number", "Name", "Area_m2"])
            for n, nm, a in rows:
                writer.writerow([n.encode("utf-8"), nm.encode("utf-8"), a])
except IOError as ex:
    forms.alert("Could not write file:\n{}".format(ex))
    sys.exit()

output.print_md("**{} room(s) under {} m2 saved to:** `{}`".format(
    len(rows), AREA_LIMIT_M2, path))
