# -*- coding: utf-8 -*-
"""__TOOLTIP__"""
# db.Addin Builder job starter. Engine: IronPython 2.7 (pyRevit default). lib/dbjob.py does the rest: tick list,
# preview, borrowing, progress with Cancel, one Undo step, warnings, result.
# For another parameter: change old(), plan() and write(). A copy reads the source parameter in plan().
from pyrevit import DB, forms, script

import dbjob
import dbui

TITLE = "__TITLE__"
COMMENTS = DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS


def old(element):
    param = element.get_Parameter(COMMENTS)
    return (param.AsString() or u"") if param else u""


def plan(elements, values):
    """One entry per element: the new text, None (no change) or dbjob.Skip(reason). Only read here."""
    if not values["value"] and not values["clear"]:
        raise dbjob.Problem("Type the new text.")          # an empty box must not empty every element
    return [(u"" if values["clear"] else values["value"]) if e.get_Parameter(COMMENTS) else dbjob.Skip("Has no Comments") for e in elements]


def write(element, new):
    return element.get_Parameter(COMMENTS).Set(new)


# One category: dbui.choose_scope(TITLE, category=DB.BuiltInCategory.OST_Doors, noun="door"). Doors and windows: a list,
# category=[DB.BuiltInCategory.OST_Doors, DB.BuiltInCategory.OST_Windows]. "Whole model" is offered only with a category.
elements, scope = dbui.choose_scope(TITLE)          # the selection, or the user chooses
if elements is None:
    script.exit()
if not elements:
    forms.alert("There is nothing in the {}.".format(scope), title=TITLE, exitscript=True)
dbjob.run(TITLE, elements, plan, write, old=old, verb="Change", 
          inputs=[dbjob.Text("value", "New Comments"), dbjob.Check("clear", "Empty the parameter instead")])
