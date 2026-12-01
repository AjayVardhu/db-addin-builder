# -*- coding: utf-8 -*-
"""Delete all view templates not used by any view. Reports count deleted.

Assumptions:
- A template is "used" if any non-template view has it assigned
  (View.ViewTemplateId). Sheets/schedules without template support are
  skipped naturally (ViewTemplateId is InvalidElementId).
- Templates that cannot be deleted (e.g. error on delete) are skipped and
  reported separately.
- Runs in a single transaction; nothing is deleted if the user cancels.
"""
from pyrevit import revit, forms, script
from Autodesk.Revit.DB import (
    FilteredElementCollector, View, ElementId, Transaction
)

doc = revit.doc
out = script.get_output()

all_views = list(FilteredElementCollector(doc).OfClass(View))

templates = [v for v in all_views if v.IsTemplate]

# Collect template ids referenced by non-template views
used_ids = set()
for v in all_views:
    if v.IsTemplate:
        continue
    try:
        tid = v.ViewTemplateId
    except Exception:
        continue
    if tid and tid != ElementId.InvalidElementId:
        used_ids.add(tid.IntegerValue)

unused = [t for t in templates if t.Id.IntegerValue not in used_ids]

if not unused:
    forms.alert("No unused view templates found.", exitscript=True)

if not forms.alert(
    "Delete {} unused view template(s) out of {}?".format(
        len(unused), len(templates)),
    yes=True, no=True
):
    script.exit()

deleted = 0
failed = []
with revit.Transaction("Delete unused view templates"):
    for t in unused:
        name = t.Name
        try:
            doc.Delete(t.Id)
            deleted += 1
        except Exception as ex:
            failed.append((name, str(ex)))

out.print_md("**Deleted {} unused view template(s).**".format(deleted))
if failed:
    out.print_md("Could not delete {}:".format(len(failed)))
    for n, e in failed:
        out.print_md("- {} ({})".format(n, e))

forms.alert("Deleted {} unused view template(s).".format(deleted))
