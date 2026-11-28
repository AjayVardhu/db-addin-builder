# -*- coding: utf-8 -*-
"""Card 9 test: what Esc does during a pick. Changes nothing in the model."""
# Revit test for references/picking.md. Engine: IronPython 2.7 (pyRevit default).
# Build a button with db_new_pyrevit.py, then replace its script.py with this file.
#
# A  raw pick, not handled  -> shows the real error text Revit gives on Esc (for the error decoder)
# B  raw pick, handled      -> Esc must end quietly
# C  pyRevit helper         -> Esc must return None

from pyrevit import revit, UI, forms, script
from Autodesk.Revit.Exceptions import OperationCanceledException

TOOL_TITLE = "Pick Esc Test"
uidoc = revit.uidoc
output = script.get_output()

choice = forms.CommandSwitchWindow.show(
    ["A - raw pick, not handled", "B - raw pick, handled", "C - pyRevit pick_element"],
    message="Pick a test, then press Esc at the pick prompt")
if not choice:
    script.exit()

if choice.startswith("A"):
    # Deliberately caught broadly here, only to print what Revit raised.  db-check would accept it
    # because the type is named below; a real tool uses the pattern in test B.
    try:
        uidoc.Selection.PickObject(UI.Selection.ObjectType.Element, "TEST A: press Esc now")
        output.print_md("**A:** an element was picked. Run again and press Esc.")
    except Exception as error:
        output.print_md("## A - what Revit raised on Esc")
        output.print_md("Type: `{}`".format(type(error).__name__))
        output.print_md("Is OperationCanceledException: **{}**".format(isinstance(error, OperationCanceledException)))
        output.print_md("Message: `{}`".format(error))

elif choice.startswith("B"):
    try:
        picked = uidoc.Selection.PickObject(UI.Selection.ObjectType.Element, "TEST B: press Esc now")
    except OperationCanceledException:
        forms.alert("B: Esc was handled. No error window. PASS if you see only this message.",
                    title=TOOL_TITLE, exitscript=True)
    output.print_md("**B:** picked element id {}. Run again and press Esc.".format(picked.ElementId))

else:
    element = revit.pick_element("TEST C: press Esc now")
    if element is None:
        forms.alert("C: revit.pick_element returned None on Esc. PASS.", title=TOOL_TITLE)
    else:
        output.print_md("**C:** picked {}. Run again and press Esc.".format(output.linkify(element.Id)))
