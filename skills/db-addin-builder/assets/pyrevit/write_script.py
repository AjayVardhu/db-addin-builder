# -*- coding: utf-8 -*-
"""__TOOLTIP__"""
# Starter from db.Addin Builder. Engine: IronPython 2.7 (pyRevit default).
# What it does: sets one text parameter on the selected elements, in one undo step,
# skips what it cannot edit, and reports exactly what changed.
# Edit the settings below, then replace the "write" line with your own change.

from pyrevit import revit, DB, forms, script

import dbcompat
import dbui

TOOL_TITLE = "__TITLE__"
PARAM = DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS   # the parameter to write. Revit's own parameters
                              # by BuiltInParameter work in any Revit language; for your own parameter
                              # write its name, e.g. "Fire Rating"
PARAM_LABEL = "Comments"     # the name shown to the user in messages
NEW_VALUE = "CHECKED"        # the value to write

doc = revit.doc
output = script.get_output()


def get_targets():
    """Use the selection. With no selection, the user chooses: pick now or the active view."""
    found, scope = dbui.choose_scope(TOOL_TITLE)
    if not found:
        script.exit()
    return found, scope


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


def split_editable(elements):
    """Separate what can be written from what must be skipped, with a reason for each skip."""
    editable, skipped = [], []
    for el in elements:
        param = dbcompat.find_param(el, PARAM)
        if param is None:
            skipped.append((el, "No '{}' parameter".format(PARAM_LABEL)))
        elif param.IsReadOnly:
            skipped.append((el, "'{}' is read-only".format(PARAM_LABEL)))
        elif param.StorageType != DB.StorageType.String:
            skipped.append((el, "'{}' is not a text parameter".format(PARAM_LABEL)))
        elif param.AsString() == NEW_VALUE:
            skipped.append((el, "Already '{}'".format(NEW_VALUE)))
        else:
            reason = worksharing_reason(el)
            if reason:
                skipped.append((el, reason))
            else:
                editable.append((el, param))
    return editable, skipped


elements, scope = get_targets()
editable, skipped = split_editable(elements)

if not editable:
    forms.alert("Nothing to change. {} element(s) checked; the reasons are in the output window.".format(
        len(elements)), title=TOOL_TITLE)
    output.print_md("## {}".format(TOOL_TITLE))
    output.print_table(
        table_data=[[output.linkify(el.Id), reason] for el, reason in skipped],
        columns=["Element", "Why skipped"],
        title="Nothing was changed")
    script.exit()

question = "Set '{}' to '{}' on {} element(s) from the {}?".format(
    PARAM_LABEL, NEW_VALUE, len(editable), scope)
if skipped:
    question += "\n\n{} element(s) will be skipped. The reasons are listed afterwards.".format(len(skipped))
# Buttons that say what happens, not Yes and No (references/ux-patterns.md).
write_label = "Set '{}' on {} element(s)".format(PARAM_LABEL, len(editable))
if forms.alert(question, title=TOOL_TITLE, options=[write_label, "Cancel"]) != write_label:
    script.exit()

# Our own transaction, not "with revit.Transaction(...)": pyRevit's wrapper does not tell the
# script when Revit refuses the commit, and the report below must only count what Revit kept.
changed, refused = [], []
t = DB.Transaction(doc, "Set {} on elements".format(PARAM_LABEL))
t.Start()
try:
    for el, param in editable:
        if param.Set(NEW_VALUE):      # <- the write. Replace with your own change.
            changed.append(el)
        else:
            refused.append((el, "Revit refused the value"))
    kept = t.Commit() == DB.TransactionStatus.Committed
except Exception:
    if t.HasStarted() and not t.HasEnded():
        t.RollBack()
    # Never the raw exception text (always-on rule 7).
    forms.alert("Nothing was changed. The change stopped before it finished. Check the selected elements "
                "and run again.", title=TOOL_TITLE, exitscript=True)

output.print_md("## {}".format(TOOL_TITLE))
if not kept:
    output.print_md("**Nothing was changed.** Revit did not keep the change; "
                    "the warning or error it showed explains why.")
    script.exit()

skipped.extend(refused)
output.print_md("**Changed:** {}  |  **Skipped:** {}  |  Scope: {}".format(len(changed), len(skipped), scope))
if skipped:
    output.print_table(
        table_data=[[output.linkify(el.Id), reason] for el, reason in skipped],
        columns=["Element", "Why skipped"],
        title="Skipped elements")
if changed:
    output.print_md("One Ctrl+Z undoes this whole change.")

note = dbcompat.environment_note()   # names the setup when it is not the reference one
if note:
    output.print_md("*{}*".format(note))
