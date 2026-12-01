# -*- coding: utf-8 -*-
"""Deletes all view templates that no view uses, and reports how many were deleted."""
# Engine: IronPython 2.7 (pyRevit default). Written without f-strings or type hints.
# Assumptions (no answers available):
#  - "No view uses it" means no non-template view (plan, section, 3D, schedule, legend...)
#    has it as its View Template. Templates assigned only as a view type's default for NEW
#    views (ViewFamilyType.DefaultTemplateId) are not counted as use; Revit simply clears that default.
#  - Scope is the whole model (this is a model-wide cleanup), so the user confirms the exact count first.
#  - Revit year/pyRevit version unknown: only long-standing API members are used
#    (View.IsTemplate, View.ViewTemplateId, Document.Delete). Not run in Revit.

from System.Collections.Generic import List
from pyrevit import revit, DB, forms, script

TOOL_TITLE = "Delete Unused View Templates"

doc = revit.doc
output = script.get_output()


def worksharing_reason(el):
    """Why a workshared element cannot be edited now, or None if it can."""
    if not doc.IsWorkshared:
        return None
    if DB.WorksharingUtils.GetCheckoutStatus(doc, el.Id) == DB.CheckoutStatus.OwnedByOtherUser:
        return "Owned by {}".format(DB.WorksharingUtils.GetWorksharingTooltipInfo(doc, el.Id).Owner)
    updates = DB.WorksharingUtils.GetModelUpdatesStatus(doc, el.Id)
    if updates in (DB.ModelUpdatesStatus.UpdatedInCentral, DB.ModelUpdatesStatus.DeletedInCentral):
        return "Changed in central - Reload Latest first"
    return None


def find_unused_templates():
    """Return (unused, total_templates). Reads only."""
    templates = []
    used_ids = set()
    for view in DB.FilteredElementCollector(doc).OfClass(DB.View):
        if view.IsTemplate:
            templates.append(view)
            continue
        tid = view.ViewTemplateId
        if tid is not None and tid != DB.ElementId.InvalidElementId:
            used_ids.add(tid.ToString())      # string key works for any Revit year's id type
    unused = [t for t in templates if t.Id.ToString() not in used_ids]
    return unused, len(templates)


unused, total = find_unused_templates()

if not unused:
    forms.alert("Nothing to delete. {} view template(s) in the model, all in use.".format(total),
                title=TOOL_TITLE)
    script.exit()

deletable, skipped = [], []
for tmpl in unused:
    reason = worksharing_reason(tmpl)
    if reason:
        skipped.append((tmpl, reason))
    else:
        deletable.append(tmpl)

if not deletable:
    forms.alert("Nothing was deleted. {} unused template(s) found, but none can be edited now. "
                "Reasons are in the output window.".format(len(unused)), title=TOOL_TITLE)
    output.print_md("## {}".format(TOOL_TITLE))
    output.print_table(
        table_data=[[output.linkify(t.Id), t.Name, why] for t, why in skipped],
        columns=["Element", "Template", "Why skipped"],
        title="Nothing was changed")
    script.exit()

question = "Delete {} unused view template(s)?\n\n{} view template(s) exist in the model; {} are used by views and stay.".format(
    len(deletable), total, total - len(unused))
if skipped:
    question += "\n\n{} unused template(s) cannot be edited now and will be skipped.".format(len(skipped))
delete_label = "Delete {} view template(s)".format(len(deletable))
if forms.alert(question, title=TOOL_TITLE, options=[delete_label, "Cancel"]) != delete_label:
    script.exit()

# Keep names and ids now; elements are gone after deletion.
names = dict((t.Id.ToString(), t.Name) for t in deletable)
deleted_names, failed = [], []

# Own transaction (not "with revit.Transaction") so we know whether Revit kept the commit.
kept = False
t = DB.Transaction(doc, "Delete unused view templates")
t.Start()
try:
    for tmpl in deletable:
        tid = tmpl.Id
        try:
            removed = doc.Delete(tid)   # returns every id removed
        except Exception:
            failed.append((tid, names[tid.ToString()], "Revit would not delete it"))
            continue
        if removed is not None and removed.Count > 0:
            deleted_names.append(names[tid.ToString()])
        else:
            failed.append((tid, names[tid.ToString()], "Revit would not delete it"))
    kept = t.Commit() == DB.TransactionStatus.Committed
except Exception:
    if t.HasStarted() and not t.HasEnded():
        t.RollBack()
    forms.alert("Nothing was deleted. The change stopped before it finished. Run again.",
                title=TOOL_TITLE, exitscript=True)

output.print_md("## {}".format(TOOL_TITLE))
if not kept:
    output.print_md("**Nothing was deleted.** Revit did not keep the change; "
                    "the warning or error it showed explains why.")
    script.exit()

# Count only after the commit returned Committed.
count = len(deleted_names)
output.print_md("**Deleted: {} unused view template(s)**  |  Skipped: {}  |  Scope: whole model".format(
    count, len(skipped) + len(failed)))
if deleted_names:
    output.print_table(table_data=[[n] for n in sorted(deleted_names)],
                       columns=["Deleted template"], title="Deleted")
rows = [[output.linkify(tmpl.Id), tmpl.Name, why] for tmpl, why in skipped]
rows += [[output.linkify(i), n, why] for i, n, why in failed]
if rows:
    output.print_table(table_data=rows, columns=["Element", "Template", "Why skipped"],
                       title="Skipped")
output.print_md("One Ctrl+Z restores them all.")
forms.alert("Deleted {} unused view template(s).".format(count), title=TOOL_TITLE)
