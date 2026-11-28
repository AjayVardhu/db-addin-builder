# -*- coding: utf-8 -*-
"""__TOOLTIP__"""
# Starter from db.Addin Builder. Engine: IronPython 2.7 (pyRevit default).
# What it does: lists elements whose parameter is empty. It only reads; the model is never changed.
# Edit the settings below to audit something else.

from pyrevit import revit, DB, forms, script

import dbcompat

TOOL_TITLE = "__TITLE__"
CATEGORY = DB.BuiltInCategory.OST_Doors     # what to check
PARAM = DB.BuiltInParameter.ALL_MODEL_MARK  # the parameter that should be filled in. Revit's own
                                            # parameters by BuiltInParameter work in any Revit language;
                                            # for your own parameter write its name, e.g. "Fire Rating"
PARAM_LABEL = "Mark"                        # the name shown to the user in messages

doc = revit.doc
output = script.get_output()


def get_targets():
    """Use the selection. With no selection, check the whole model and say so."""
    selected = [el for el in revit.get_selection().elements
                if el.Category and el.Category.Id == DB.ElementId(CATEGORY)]
    if selected:
        return selected, "selection"
    collector = DB.FilteredElementCollector(doc).OfCategory(CATEGORY)
    return list(collector.WhereElementIsNotElementType()), "whole model"


def is_empty(el):
    param = dbcompat.find_param(el, PARAM)
    if param is None:
        return True
    if not param.HasValue:
        return True
    text = param.AsString() if param.StorageType == DB.StorageType.String else param.AsValueString()
    return not (text or "").strip()


elements, scope = get_targets()
missing = [el for el in elements if is_empty(el)]

output.print_md("## {}".format(TOOL_TITLE))
output.print_md("**Checked:** {} ({})  |  **Empty '{}':** {}".format(
    len(elements), scope, PARAM_LABEL, len(missing)))

if missing:
    output.print_table(
        table_data=[[output.linkify(el.Id), el.Name] for el in missing],
        columns=["Element", "Name"],
        title="Elements with no {}".format(PARAM_LABEL))
    if forms.alert("{} element(s) have no {}.\n\nSelect them in Revit?".format(len(missing), PARAM_LABEL),
                   title=TOOL_TITLE, yes=True, no=True):
        revit.get_selection().set_to([el.Id for el in missing])
else:
    output.print_md("Nothing to fix.")
