# -*- coding: utf-8 -*-
"""Tests what db_rehearse.py assumes about Revit, in the open model. Everything it does is rolled back.
Use a copy of a project with a few doors, rooms and sheets. Engine: IronPython 2.7 (pyRevit default)."""
import sys

from pyrevit import DB, HOST_APP, forms, revit, script
from System.Collections.Generic import List

TITLE = "Compare With Rehearsal"
doc = revit.doc
output = script.get_output()
BIP, BIC = DB.BuiltInParameter, DB.BuiltInCategory
MISSING = "no such element in this model"


class Nothing(Exception):
    """The model has nothing to test this on."""


def need(found):
    for one in found:
        return one
    raise Nothing()


def of(category):
    return DB.FilteredElementCollector(doc).OfCategory(category).WhereElementIsNotElementType()


def views(kind="FloorPlan"):
    found = DB.FilteredElementCollector(doc).OfClass(DB.View)
    return [v for v in found if not v.IsTemplate and str(v.ViewType) == kind]


def door(test=lambda d: True):
    return need(d for d in of(BIC.OST_Doors) if d.GroupId == DB.ElementId.InvalidElementId and test(d))


def mark(element):
    return element.get_Parameter(BIP.ALL_MODEL_MARK)


class Answer(DB.IFailuresPreprocessor):
    """Collects the warnings of a commit, then lets Revit go on or roll back."""

    def __init__(self, result):
        self.result, self.texts = result, []

    def PreprocessFailures(self, accessor):
        for failure in accessor.GetFailureMessages():
            if failure.GetSeverity() == DB.FailureSeverity.Warning:
                self.texts.append(failure.GetDescriptionText())
                accessor.DeleteWarning(failure)
        return self.result


def commit_with(work, result):
    """(what Commit returned, the warnings) of one transaction."""
    t, answer = DB.Transaction(doc, "Compare"), Answer(result)
    options = t.GetFailureHandlingOptions()
    options.SetFailuresPreprocessor(answer)
    t.SetFailureHandlingOptions(options)
    t.Start()
    work()
    return str(t.Commit()), answer.texts


# --- the assumptions: (what, what the rehearsal does, needs an open transaction, test) ------------------

def twice():
    a, b = need([(x, y) for x in of(BIC.OST_Doors) for y in [door(lambda d: d.Id != x.Id)]])
    status, texts = commit_with(lambda: (mark(a).Set("CMP-1"), mark(b).Set("CMP-1")), DB.FailureProcessingResult.Continue)
    return "%s, %s" % (status, "a warning" if texts else "no warning")


def refused():
    a, b = need([(x, y) for x in of(BIC.OST_Doors) for y in [door(lambda d: d.Id != x.Id)]])
    status, _texts = commit_with(lambda: (mark(a).Set("CMP-2"), mark(b).Set("CMP-2")), DB.FailureProcessingResult.ProceedWithRollBack)
    return "%s, Mark %s" % (status, "kept" if mark(a).AsString() == "CMP-2" else "not kept")


def view_name(text=None):
    found = views()
    if len(found) < 2:
        raise Nothing()
    found[0].Name = text or found[1].Name
    return "accepted"


def sheet_number():
    sheets = [s for s in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet)]
    if len(sheets) < 2:
        raise Nothing()
    sheets[0].SheetNumber = sheets[1].SheetNumber
    return "accepted"


def placed():
    port = need(p for p in DB.FilteredElementCollector(doc).OfClass(DB.Viewport)
                if str(doc.GetElement(p.ViewId).ViewType) != "Legend")
    return DB.Viewport.CanAddViewToSheet(doc, port.SheetId, port.ViewId)


def place_again():
    port = need(p for p in DB.FilteredElementCollector(doc).OfClass(DB.Viewport)
                if str(doc.GetElement(p.ViewId).ViewType) != "Legend")
    DB.Viewport.Create(doc, port.SheetId, port.ViewId, DB.XYZ.Zero)
    return "accepted"


def move_pinned():
    wall = need(of(BIC.OST_Walls))
    wall.Pinned = True
    DB.ElementTransformUtils.MoveElement(doc, wall.Id, DB.XYZ(1, 0, 0))
    return "moved"


def delete_host():
    one = door(lambda d: d.Host is not None)
    number = one.Id
    doc.Delete(one.Host.Id)
    return "the door is gone" if doc.GetElement(number) is None else "the door stays"


def rolled_back_element():
    block = DB.ElementId.InvalidElementId
    part = DB.SubTransaction(doc)
    part.Start()
    sheet = DB.ViewSheet.Create(doc, block)
    part.RollBack()
    return sheet.IsValidObject


def template_scale():
    view = need(v for v in views() if v.ViewTemplateId != DB.ElementId.InvalidElementId)
    view.Scale = 37
    return "accepted"


def outside():
    mark(door()).Set("CMP-3")
    return "accepted"


def two_open():
    DB.Transaction(doc, "Second").Start()
    return "accepted"


def list_for_collection():
    doc.Delete([door().Id])                     # db-check: ignore api -- the test is that Revit refuses it
    return "accepted"


def net_list():
    doc.Delete(List[DB.ElementId]([door().Id]))
    return "accepted"


def list_for_ilist():
    a, b, c = DB.XYZ(0, 0, 0), DB.XYZ(5, 0, 0), DB.XYZ(5, 5, 0)
    DB.CurveLoop.Create([DB.Line.CreateBound(a, b), DB.Line.CreateBound(b, c)])
    return "accepted"


def room_name():
    room = need(r for r in of(BIC.OST_Rooms) if r.Number)
    name = room.get_Parameter(BIP.ROOM_NAME).AsString()
    got = DB.Element.Name.GetValue(room)
    return "name and number" if got == "{} {}".format(name, room.Number) else "'{}'".format(got)


def empty_mark():
    one = door()
    mark(one).Set("")
    return "HasValue %s, AsString '%s'" % (mark(one).HasValue, mark(one).AsString())


TESTS = [
    ("room.Name is read", "error", False, lambda: need(of(BIC.OST_Rooms)).Name),
    ("the Name of a wall type is read", "error", False, lambda: need(DB.FilteredElementCollector(doc).OfClass(DB.WallType)).Name),
    ("DB.Element.Name.GetValue(wall type)", "text", False,
     lambda: "text" if DB.Element.Name.GetValue(need(DB.FilteredElementCollector(doc).OfClass(DB.WallType))) else "empty"),
    ("DB.Element.Name.GetValue(room)", "name and number", False, room_name),
    ("OfClass(Room)", "error", False, lambda: DB.FilteredElementCollector(doc).OfClass(DB.Architecture.Room).GetElementCount()),
    # db-check: ignore collector-no-filter -- the test is that Revit refuses it
    ("a collector without a filter", "error", False, lambda: DB.FilteredElementCollector(doc).GetElementCount()),
    ("a parameter is set with no transaction open", "error", False, outside),
    ("a SubTransaction with no transaction open", "error", False, lambda: str(DB.SubTransaction(doc).Start())),
    ("a second transaction while one is open", "error", True, two_open),
    ("a Python list where Revit wants ICollection", "error", True, list_for_collection),
    ("List[ElementId] where Revit wants ICollection", "accepted", True, net_list),
    ("a Python list where Revit wants IList", "accepted", False, list_for_ilist),
    ("a line shorter than Revit's tolerance", "error", False, lambda: DB.Line.CreateBound(DB.XYZ(0, 0, 0), DB.XYZ(0.0001, 0, 0)).Length),
    ("Mark is set to a number, not text", "False", True, lambda: mark(door()).Set(5)),
    ("an empty Mark", "HasValue False, AsString ''", True, empty_mark),
    ("a room is asked for a door's parameter", "None", False, lambda: need(of(BIC.OST_Rooms)).get_Parameter(BIP.DOOR_FIRE_RATING)),
    ("the Area of a room is set", "error", True, lambda: need(of(BIC.OST_Rooms)).get_Parameter(BIP.ROOM_AREA).Set(1.0)),
    ("two doors get the same Mark", "Committed, a warning", None, twice),
    ("the commit is refused", "RolledBack, Mark not kept", None, refused),
    ("a view gets a name that is taken", "error", True, view_name),
    ("a view gets a name with {", "error", True, lambda: view_name("Compare {1}")),
    ("a sheet gets a number that is taken", "error", True, sheet_number),
    ("CanAddViewToSheet for a placed view", "False", False, placed),
    ("a placed view is placed again", "error", True, place_again),
    ("the scale of a view with a template is set", "error", True, template_scale),
    ("a pinned wall is moved", "error", True, move_pinned),
    ("the wall of a door is deleted", "the door is gone", True, delete_host),
    ("IsValidObject after the creation was undone", "False", True, rolled_back_element),
]


def details(error):
    """The .NET name of an error where there is one, and the start of its text."""
    real = getattr(error, "clsException", None)
    name = real.GetType().Name if real is not None else type(error).__name__
    return "error (%s: %s)" % (name, " ".join(str(error).split())[:90])


def run(inside, test):
    """The answer of one test as text. Whatever it did is rolled back."""
    group = DB.TransactionGroup(doc, TITLE)
    group.Start()
    t = DB.Transaction(doc, TITLE) if inside else None
    try:
        if t:
            t.Start()
        return str(test())
    except Nothing:
        return MISSING
    except Exception as error:
        return details(error)
    finally:
        if t and t.HasStarted() and not t.HasEnded():
            t.RollBack()
        if group.HasStarted() and not group.HasEnded():
            group.RollBack()


def main():
    if doc is None or doc.IsFamilyDocument or doc.IsReadOnly:
        forms.alert("Open a copy of a project first.", title=TITLE, exitscript=True)
    if doc.IsWorkshared:
        forms.alert("Use a copy that is not workshared (open it with Detach, discard worksets).", title=TITLE, exitscript=True)
    if not forms.alert("This tests about 25 small changes and undoes every one of them. Is this a copy of a model?",
                       title=TITLE, yes=True, no=True):
        script.exit()
    same, other, skipped, rows = 0, 0, 0, []
    for what, expected, inside, test in TESTS:
        got = run(inside, test)
        if got == MISSING:
            skipped += 1
            verdict = "not tested"
        elif got == expected or expected == "error" and got.startswith("error"):
            same += 1
            verdict = "same"
        else:
            other += 1
            verdict = "DIFFERENT"
        rows.append([verdict, what, expected, got])
    print("%s | Revit %s | %s" % (TITLE, HOST_APP.version, " ".join(sys.version.split())[:60]))
    print("same: %d, DIFFERENT: %d, not tested: %d" % (same, other, skipped))
    for row in rows:
        print("%-10s | %s | rehearsal: %s | here: %s" % tuple(row))
    print("Every change was undone. Copy this text and send it.")


main()
