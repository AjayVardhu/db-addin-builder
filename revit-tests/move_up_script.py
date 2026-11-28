# -*- coding: utf-8 -*-
"""Moves the selected elements up by a distance you type, in the project's units. One undo step."""
# Revit test button for card 3 (units). Built from references/units.md and lib/dbcompat.py.
# Engine: IronPython 2.7 (pyRevit default).
# A negative distance moves down. Text such as 1500, 1.5 m or 3' 6" is read by Revit itself.

from pyrevit import revit, DB, forms, script

import dbcompat

TOOL_TITLE = "Move Up"

doc = revit.doc
output = script.get_output()

elements = list(revit.get_selection().elements)
if not elements:
    forms.alert("Select the elements to move first, then click Move Up again.",
                title=TOOL_TITLE, exitscript=True)

unit_name = DB.LabelUtils.GetLabelForUnit(dbcompat.length_unit(doc))
text = forms.ask_for_string(
    prompt="Move {} element(s) up by ({}):".format(len(elements), unit_name),
    title=TOOL_TITLE)
if text is None or not text.strip():
    script.exit()

distance = dbcompat.parse_length(doc, text.strip())
if distance is None:
    forms.alert("'{}' is not a length. Enter a length, for example {}.".format(
        text, dbcompat.format_length(doc, DB.UnitUtils.ConvertToInternalUnits(1000, DB.UnitTypeId.Millimeters))),
        title=TOOL_TITLE, exitscript=True)
if abs(distance) < 1e-9:
    forms.alert("The distance is zero. Nothing to move.", title=TOOL_TITLE, exitscript=True)

shown = dbcompat.format_length(doc, distance)


def skip_reason(el):
    if el.Pinned:
        return "Pinned"
    if doc.IsWorkshared:
        if DB.WorksharingUtils.GetCheckoutStatus(doc, el.Id) == DB.CheckoutStatus.OwnedByOtherUser:
            return "Owned by {}".format(DB.WorksharingUtils.GetWorksharingTooltipInfo(doc, el.Id).Owner)
        updates = DB.WorksharingUtils.GetModelUpdatesStatus(doc, el.Id)
        if updates in (DB.ModelUpdatesStatus.UpdatedInCentral, DB.ModelUpdatesStatus.DeletedInCentral):
            return "Changed in central - Reload Latest first"
    return None


movable, skipped = [], []
for el in elements:
    reason = skip_reason(el)
    if reason:
        skipped.append((el, reason))
    else:
        movable.append(el)

if not movable:
    forms.alert("Nothing can be moved. All {} selected element(s) are skipped; see the output window.".format(
        len(elements)), title=TOOL_TITLE)
    output.print_table(table_data=[[output.linkify(el.Id), r] for el, r in skipped],
                       columns=["Element", "Why skipped"], title="Nothing was moved")
    script.exit()

moved, refused = [], []
offset = DB.XYZ(0, 0, distance)
t = DB.Transaction(doc, "Move elements up {}".format(shown))
t.Start()
try:
    for el in movable:
        try:
            DB.ElementTransformUtils.MoveElement(doc, el.Id, offset)
            moved.append(el)
        except Exception as error:
            refused.append((el, "Revit refused: {}".format(error)))
    kept = t.Commit() == DB.TransactionStatus.Committed
except Exception as error:
    if t.HasStarted() and not t.HasEnded():
        t.RollBack()
    forms.alert("Nothing was moved. Revit reported:\n\n{}".format(error), title=TOOL_TITLE, exitscript=True)

output.print_md("## {}".format(TOOL_TITLE))
if not kept:
    output.print_md("**Nothing was moved.** Revit did not keep the change; the message it showed explains why.")
    script.exit()

skipped.extend(refused)
output.print_md("**Moved up {}:** {}  |  **Skipped:** {}".format(shown, len(moved), len(skipped)))
output.print_md("You typed `{}`. Revit read it as {} (internal value {:.6f} ft).".format(
    text.strip(), shown, distance))
if skipped:
    output.print_table(table_data=[[output.linkify(el.Id), r] for el, r in skipped],
                       columns=["Element", "Why skipped"], title="Skipped elements")
if moved:
    output.print_md("One Ctrl+Z undoes this whole move.")
