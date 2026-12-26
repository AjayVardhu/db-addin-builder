# -*- coding: utf-8 -*-
"""__TOOLTIP__"""
# db.Addin Builder job starter. Engine: IronPython 2.7 (pyRevit default). lib/dbjob.py does the rest: tick list,
# preview, borrowing, progress with Cancel, one Undo step, warnings, result.
# dbcompat.name_of reads every name; .Name fails in IronPython on types and rooms.
# For sheets, types or materials: change the collector, unique= and the words in dbjob.run.
import re

from pyrevit import revit, DB

import dbcompat
import dbjob

TITLE = "__TITLE__"
NOT_VIEWS = ("DrawingSheet", "ProjectBrowser", "SystemBrowser", "Internal", "Undefined")


def is_view(v):
    if v.IsTemplate or str(v.ViewType) in NOT_VIEWS:
        return False
    return not (isinstance(v, DB.ViewSchedule) and (v.IsTitleblockRevisionSchedule or v.IsInternalKeynoteSchedule))


def plan(items, values):
    """One entry per view: the new name, None (no change) or a Skip with the reason. Only read here."""
    flags = re.UNICODE if values["case"] else re.UNICODE | re.IGNORECASE
    find = re.compile(re.escape(values["find"]), flags) if values["find"] else None
    result = []
    for v in items:
        name = dbcompat.name_of(v)
        new = find.sub(lambda _m: values["replace"], name) if find else name
        if values["prefix"] and not new.startswith(values["prefix"]):
            new = values["prefix"] + new
        result.append(None if new == name else dbjob.valid_name(new) or new)
    return result


def write(v, new):
    v.Name = new


views = sorted((v for v in DB.FilteredElementCollector(revit.doc).OfClass(DB.View) if is_view(v)),
               key=lambda v: (str(v.ViewType), dbcompat.name_of(v)))
dbjob.run(TITLE, views, plan, write, old=dbcompat.name_of, name=dbcompat.name_of, noun="view",
          verb="Rename", done="Renamed", choose="Which views do you want to rename?",
          detail=lambda v: str(v.ViewType), unique=lambda v: str(v.ViewType), everyone=views,
          inputs=[dbjob.Text("find", "Find"), dbjob.Text("replace", "Replace with"),
                  dbjob.Text("prefix", "Prefix (optional)"), dbjob.Check("case", "Match case", True)])
