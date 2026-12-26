# -*- coding: utf-8 -*-
"""__TOOLTIP__"""
# Starter from db.Addin Builder. Engine: IronPython 2.7 (pyRevit default).
# What it does: opens a small window laid out like Revit's own dialogs. It says what is in scope,
# takes one value, shows a preview of every change, and writes only after OK: one undo step,
# skips what it cannot edit, and reports exactly what changed. Cancel or Esc changes nothing.
# The window is modal (Revit waits while it is open), so it needs no external event.
# Edit the settings below, then replace the "write" line with your own change.

from pyrevit import revit, DB, forms, script

import dbcompat
import dbtheme
import dbui

TOOL_TITLE = "__TITLE__"
PARAM = DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS   # the parameter to write. Revit's own parameters
                              # by BuiltInParameter work in any Revit language; for your own parameter
                              # write its name, e.g. "Fire Rating"
PARAM_LABEL = "Comments"     # the name shown to the user
DEFAULT_VALUE = "CHECKED"    # used the first time; afterwards the window remembers the last value
PREVIEW_ROWS = 200           # the preview lists at most this many changes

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


def read_rows(elements):
    """Read each element once, before the window opens: (element, parameter, current text, reason).
    reason says why it can never be written; None means it can."""
    rows = []
    for el in elements:
        param = dbcompat.find_param(el, PARAM)
        if param is None:
            rows.append((el, None, None, "No '{}' parameter".format(PARAM_LABEL)))
        elif param.IsReadOnly:
            rows.append((el, param, None, "'{}' is read-only".format(PARAM_LABEL)))
        elif param.StorageType != DB.StorageType.String:
            rows.append((el, param, None, "'{}' is not a text parameter".format(PARAM_LABEL)))
        else:
            rows.append((el, param, param.AsString() or "", worksharing_reason(el)))
    return rows


def plan(rows, new_value):
    """Split the rows for one value: what will be written, and what is skipped with its reason."""
    editable, skipped = [], []
    for el, param, current, reason in rows:
        if reason:
            skipped.append((el, reason))
        elif current == new_value:
            skipped.append((el, "Already '{}'".format(new_value)))
        else:
            editable.append((el, param, current))
    return editable, skipped


class OptionsWindow(forms.WPFWindow):
    """The dialog. It only collects the value; the model is written after it closes."""

    def __init__(self, xaml_file, rows, scope, start_value):
        forms.WPFWindow.__init__(self, xaml_file)
        dbtheme.apply(self)                                 # Revit's light or dark look
        self.Title = TOOL_TITLE
        self.rows = rows
        self.accepted = False
        self.value = start_value
        self.scope_tb.Text = "Set '{}' on {} from the {}.".format(
            PARAM_LABEL, dbui.count_text(len(rows), "element"), scope)
        self.value_tb.TextChanged += self.value_changed     # connected here, after every control exists
        self.value_tb.Text = start_value
        self.refresh()
        self.value_tb.Focus()
        self.value_tb.SelectAll()

    def value_changed(self, sender, args):
        self.refresh()

    def refresh(self):
        """Show what OK would do with the value typed so far."""
        new_value = self.value_tb.Text
        editable, skipped = plan(self.rows, new_value)
        self.summary_tb.Text = "Will change: {}.  Will skip: {}.".format(len(editable), len(skipped))
        reasons = ["{} - {}".format(count, reason) for reason, count in dbui.group_reasons(skipped)[:3]]
        if len(editable) > PREVIEW_ROWS:
            reasons.append("The list shows the first {}.".format(PREVIEW_ROWS))
        self.reasons_tb.Text = "\n".join(reasons)
        self.preview_lb.ItemsSource = [
            dbui.PreviewRow("{} [{}]".format(dbcompat.name_of(el), dbcompat.id_value(el.Id)), current, new_value)
            for el, _param, current in editable[:PREVIEW_ROWS]]
        # The button says what it will do. Nothing to change: it is off, Cancel still works.
        self.ok_btn.Content = "Set on {}".format(dbui.count_text(len(editable), "element")) if editable else "Set"
        self.ok_btn.IsEnabled = bool(editable)

    def ok_click(self, sender, args):
        self.value = self.value_tb.Text
        self.accepted = True
        self.Close()


elements, scope = dbui.choose_scope(TOOL_TITLE)
if not elements:
    script.exit()

settings = dbui.Settings(TOOL_TITLE)
rows = read_rows(elements)
window = OptionsWindow("ui.xaml", rows, scope, settings.get("value", DEFAULT_VALUE))
window.show_dialog()
if not window.accepted:
    script.exit()                 # Cancel, Esc or the X: nothing was changed

NEW_VALUE = window.value
settings.set("value", NEW_VALUE)
editable, skipped = plan(rows, NEW_VALUE)

# Our own transaction, not "with revit.Transaction(...)": pyRevit's wrapper does not tell the
# script when Revit refuses the commit, and the report below must only count what Revit kept.
changed, refused = [], []
t = DB.Transaction(doc, "Set {} on elements".format(PARAM_LABEL))
t.Start()
try:
    for el, param, _current in editable:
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
for reason, count in dbui.group_reasons(skipped):
    output.print_md("- {} skipped: {}".format(count, reason))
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
