# File: MarkDoorsChecked.pushbutton/script.py
# -*- coding: utf-8 -*-
"""Set the instance Comments parameter to "CHECKED" on every door.

Workshared-safe: doors are borrowed from central first, and any door that
another user owns (or that is out of date with central) is skipped and
listed instead of failing the whole run.
"""
# Assumptions (nobody was available to confirm):
# - "Every door" = every door INSTANCE in the active (host) model, in all
#   phases, design options and groups. Doors in linked models are not touched.
# - "Comments" = the built-in instance Comments parameter, not Type Comments.
# - Existing comment text is overwritten (not appended to).
# - The script does not synchronise. Doors it borrows stay borrowed by you
#   until you Synchronize with Central.
# - Written for IronPython 2.7 (pyRevit default engine); also runs on CPython.

__title__ = "Doors\nCHECKED"
__author__ = "AV"

from System.Collections.Generic import List

from Autodesk.Revit import DB
from pyrevit import forms, revit, script

VALUE = "CHECKED"

doc = revit.doc
output = script.get_output()


def get_comments_param(door):
    return door.get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)


def owner_of(element_id):
    try:
        return DB.WorksharingUtils.GetWorksharingTooltipInfo(doc, element_id).Owner or "?"
    except Exception:
        return "?"


def main():
    if doc.IsFamilyDocument:
        forms.alert("Run this in a project, not in the family editor.", exitscript=True)
    if doc.IsReadOnly:
        forms.alert("This model is read-only.", exitscript=True)

    doors = (DB.FilteredElementCollector(doc)
             .OfCategory(DB.BuiltInCategory.OST_Doors)
             .WhereElementIsNotElementType()
             .ToElements())

    if not doors:
        forms.alert("No doors found in this model.", exitscript=True)

    # Sort out what actually needs changing, so we do not borrow doors needlessly.
    already_ok = 0
    skipped = []   # (ElementId, reason)
    todo = []      # doors to change
    for door in doors:
        param = get_comments_param(door)
        if param is None:
            skipped.append((door.Id, "No Comments parameter"))
        elif param.AsString() == VALUE:
            already_ok += 1
        elif param.IsReadOnly:
            skipped.append((door.Id, "Comments parameter is read-only"))
        else:
            todo.append(door)

    if not todo and not skipped:
        forms.alert("All {} doors already say {}.".format(already_ok, VALUE))
        return

    if todo and not forms.alert(
            "Set Comments to \"{}\" on {} door(s)?\n\n"
            "Existing comments on those doors will be overwritten."
            .format(VALUE, len(todo)),
            yes=True, no=True):
        return

    # Worksharing: borrow the doors first; leave alone whatever we cannot get.
    if todo and doc.IsWorkshared:
        ids = List[DB.ElementId]([d.Id for d in todo])
        try:
            got = DB.WorksharingUtils.CheckoutElements(doc, ids)
        except Exception as err:
            forms.alert(
                "Could not borrow the doors from the central model, so nothing "
                "was changed.\n\n{}".format(err),
                exitscript=True)
        got = set(got)

        editable = []
        for door in todo:
            if door.Id not in got:
                skipped.append((door.Id, "Owned by {}".format(owner_of(door.Id))))
                continue
            status = DB.WorksharingUtils.GetModelUpdatesStatus(doc, door.Id)
            if status in (DB.ModelUpdatesStatus.UpdatedInCentral,
                          DB.ModelUpdatesStatus.DeletedInCentral):
                skipped.append((door.Id, "Out of date - Reload Latest, then run again"))
                continue
            editable.append(door)
        todo = editable

    changed = 0
    if todo:
        t = DB.Transaction(doc, "Set door Comments to " + VALUE)
        t.Start()
        try:
            for door in todo:
                try:
                    if get_comments_param(door).Set(VALUE):
                        changed += 1
                    else:
                        skipped.append((door.Id, "Revit refused the value"))
                except Exception as err:
                    skipped.append((door.Id, str(err)))
            if t.Commit() != DB.TransactionStatus.Committed:
                changed = 0
                forms.alert("The change was rolled back by Revit. No doors were changed.",
                            exitscript=True)
        except Exception:
            if t.HasStarted() and not t.HasEnded():
                t.RollBack()
            raise

    # Report
    output.print_md("## Doors: Comments = {}".format(VALUE))
    output.print_md("- Doors in model: **{}**".format(len(doors)))
    output.print_md("- Changed now: **{}**".format(changed))
    output.print_md("- Already {}: **{}**".format(VALUE, already_ok))
    output.print_md("- Not changed: **{}**".format(len(skipped)))
    if skipped:
        output.print_table(
            table_data=[[output.linkify(eid), reason] for eid, reason in skipped],
            title="Doors NOT changed",
            columns=["Door", "Reason"])
    if changed and doc.IsWorkshared:
        output.print_md("**Synchronize with Central** to publish the change and "
                        "release the borrowed doors.")


main()
