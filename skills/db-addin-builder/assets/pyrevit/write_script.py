# -*- coding: utf-8 -*-
"""__TOOLTIP__"""
# Starter from db.Addin Builder. Engine: IronPython 2.7 (pyRevit default).
# What it does: sets one text parameter on the selected elements, in one undo step,
# skips what it cannot edit, and reports exactly what changed.
# Edit the two settings below, then replace the "write" line with your own change.

from pyrevit import revit, DB, forms, script

TOOL_TITLE = "__TITLE__"
PARAM_NAME = "Comments"      # the parameter to write
NEW_VALUE = "CHECKED"        # the value to write

doc = revit.doc
output = script.get_output()


def get_targets():
    """Use the selection. With no selection, offer the active view and say so."""
    elements = list(revit.get_selection().elements)
    if elements:
        return elements, "selection"
    use_view = forms.alert(
        "Nothing is selected.\n\nUse every element visible in the active view instead?",
        title=TOOL_TITLE, yes=True, no=True)
    if not use_view:
        script.exit()
    collector = DB.FilteredElementCollector(doc, doc.ActiveView.Id)
    return list(collector.WhereElementIsNotElementType()), "active view"


def split_editable(elements):
    """Separate what can be written from what must be skipped, with a reason for each skip."""
    editable, skipped = [], []
    for el in elements:
        param = el.LookupParameter(PARAM_NAME)
        if param is None:
            skipped.append((el, "No '{}' parameter".format(PARAM_NAME)))
        elif param.IsReadOnly:
            skipped.append((el, "'{}' is read-only".format(PARAM_NAME)))
        elif param.StorageType != DB.StorageType.String:
            skipped.append((el, "'{}' is not a text parameter".format(PARAM_NAME)))
        elif doc.IsWorkshared and DB.WorksharingUtils.GetCheckoutStatus(
                doc, el.Id) == DB.CheckoutStatus.OwnedByOtherUser:
            owner = DB.WorksharingUtils.GetWorksharingTooltipInfo(doc, el.Id).Owner
            skipped.append((el, "Owned by {}".format(owner)))
        else:
            editable.append((el, param))
    return editable, skipped


elements, scope = get_targets()
editable, skipped = split_editable(elements)

if not editable:
    forms.alert("Nothing to change. {} element(s) checked, none can take '{}'.".format(
        len(elements), PARAM_NAME), title=TOOL_TITLE, exitscript=True)

question = "Set '{}' to '{}' on {} element(s) from the {}?".format(
    PARAM_NAME, NEW_VALUE, len(editable), scope)
if skipped:
    question += "\n\n{} element(s) will be skipped. The reasons are listed afterwards.".format(len(skipped))
if not forms.alert(question, title=TOOL_TITLE, yes=True, no=True):
    script.exit()

changed = 0
with revit.Transaction("Set {} on elements".format(PARAM_NAME)):
    for el, param in editable:
        if param.Set(NEW_VALUE):      # <- the write. Replace with your own change.
            changed += 1
        else:
            skipped.append((el, "Revit refused the value"))

output.print_md("## {}".format(TOOL_TITLE))
output.print_md("**Changed:** {}  |  **Skipped:** {}  |  Scope: {}".format(changed, len(skipped), scope))
if skipped:
    output.print_table(
        table_data=[[output.linkify(el.Id), reason] for el, reason in skipped],
        columns=["Element", "Why skipped"],
        title="Skipped elements")
output.print_md("One Ctrl+Z undoes this whole change.")
