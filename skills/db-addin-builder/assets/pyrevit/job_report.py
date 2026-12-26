# -*- coding: utf-8 -*-
"""__TOOLTIP__"""
# db.Addin Builder report starter. Engine: IronPython 2.7 (pyRevit default). Reads only.
# One function per check; lib/dbreport.py does the summary, tables, links, and a check that fails.
from pyrevit import revit, DB

import dbreport

doc = revit.doc
NOT_PLACED = ("DrawingSheet", "ProjectBrowser", "SystemBrowser", "Internal", "Undefined", "PanelSchedule", "Report",
              "CostReport", "LoadsReport", "PresureLossReport", "SystemsAnalysisReport")     # Revit's own spelling


def every(kind):
    return DB.FilteredElementCollector(doc).OfClass(kind)


def warnings():
    groups = {}
    for warning in doc.GetWarnings():
        groups.setdefault(warning.GetDescriptionText(), []).append(warning)
    rows = [(text, len(found), list(set(i for w in found for i in w.GetFailingElements())))
            for text, found in sorted(groups.items(), key=lambda pair: -len(pair[1]))]
    return sum(len(found) for found in groups.values()), rows           # (number found, rows)


def views_not_on_sheets():
    """Schedules are placed as ScheduleSheetInstance, not as a viewport. Panel schedules are left out."""
    views = [v for v in every(DB.View) if not v.IsTemplate and str(v.ViewType) not in NOT_PLACED]
    placed = set(port.ViewId for port in every(DB.Viewport)) | set(s.ScheduleId for s in every(DB.ScheduleSheetInstance))
    placed |= set(v.GetPrimaryViewId() for v in views if v.Id in placed)     # its dependent view is on a sheet
    views = [v for v in views if v.Id not in placed and not (isinstance(v, DB.ViewSchedule) and (
        v.IsTitleblockRevisionSchedule or v.IsInternalKeynoteSchedule))]
    return [(str(v.ViewType), v.Name, v.Id) for v in sorted(views, key=lambda v: (str(v.ViewType), v.Name))]


dbreport.show("__TITLE__", [
    # title, column names, function: rows of text or numbers, with the ids to select last
    ("Warnings", ["Warning", "Times"], warnings),
    ("Views not on a sheet", ["Type", "View"], views_not_on_sheets),
])
