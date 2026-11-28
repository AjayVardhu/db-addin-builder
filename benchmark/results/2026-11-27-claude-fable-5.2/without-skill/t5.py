# File: SetSillHeight.pushbutton/script.py
# -*- coding: utf-8 -*-
"""Ask for a sill height and set it on all selected windows."""

__title__ = "Set Sill\nHeight"
__doc__ = "Select windows, run, type a sill height. It is applied to every selected window."

from pyrevit import revit, DB, forms, script

# ASSUMPTIONS (nobody was available to ask):
# - Runs under pyRevit's default IronPython engine (out-parameters come back as tuples).
# - The value is typed in the project's length units (e.g. "900" in a mm project,
#   or 3' 0" in an imperial one); Revit's own parser converts it to internal feet.
# - "Sill height" means the built-in instance parameter "Sill Height"
#   (INSTANCE_SILL_HEIGHT_PARAM), i.e. the offset from the window's host level.
# - Non-window elements in the selection are ignored rather than treated as an error.
# - Only pre-selected elements are used; the script does not prompt to pick.

doc = revit.doc
units = doc.GetUnits()

# Revit 2021+ uses SpecTypeId; older versions use UnitType.
try:
    LENGTH_SPEC = DB.SpecTypeId.Length
    NEW_UNITS_API = True
except AttributeError:
    LENGTH_SPEC = DB.UnitType.UT_Length
    NEW_UNITS_API = False


def format_length(value_ft):
    """Internal feet -> text in project units (used for the prompt default)."""
    try:
        if NEW_UNITS_API:
            return DB.UnitFormatUtils.Format(units, LENGTH_SPEC, value_ft, True)
        return DB.UnitFormatUtils.Format(units, LENGTH_SPEC, value_ft, False, True)
    except Exception:
        return ""


def parse_length(text):
    """Text in project units -> internal feet, or None if it cannot be parsed."""
    try:
        ok, value_ft = DB.UnitFormatUtils.TryParse(units, LENGTH_SPEC, text)
    except Exception:
        return None
    return value_ft if ok else None


# --- collect selected windows -------------------------------------------------
windows_cat_id = DB.ElementId(DB.BuiltInCategory.OST_Windows)
windows = [
    el for el in revit.get_selection().elements
    if isinstance(el, DB.FamilyInstance)
    and el.Category is not None
    and el.Category.Id == windows_cat_id
]

if not windows:
    forms.alert("No windows selected. Select one or more windows and run again.",
                exitscript=True)

# --- ask for the sill height --------------------------------------------------
first_param = windows[0].get_Parameter(DB.BuiltInParameter.INSTANCE_SILL_HEIGHT_PARAM)
default_text = format_length(first_param.AsDouble()) if first_param else ""

answer = forms.ask_for_string(
    default=default_text,
    prompt="Sill height for {} selected window(s), in project length units:".format(len(windows)),
    title="Set Sill Height",
)
if answer is None or not answer.strip():
    script.exit()  # cancelled

sill_ft = parse_length(answer.strip())
if sill_ft is None:
    forms.alert("'{}' is not a valid length in the project units.".format(answer),
                exitscript=True)

# --- apply --------------------------------------------------------------------
done = 0
skipped = []  # (element id, reason)

with revit.Transaction("Set Sill Height"):
    for win in windows:
        param = win.get_Parameter(DB.BuiltInParameter.INSTANCE_SILL_HEIGHT_PARAM)
        if param is None:
            skipped.append((win.Id, "no Sill Height parameter"))
        elif param.IsReadOnly:
            # e.g. nested windows, or windows inside a group / design option
            skipped.append((win.Id, "Sill Height is read-only"))
        else:
            try:
                param.Set(sill_ft)
                done += 1
            except Exception as err:
                skipped.append((win.Id, str(err)))

# --- report -------------------------------------------------------------------
if skipped:
    output = script.get_output()
    output.print_md("**Sill height set on {} window(s); {} skipped:**".format(done, len(skipped)))
    for el_id, reason in skipped:
        print("{} - {}".format(output.linkify(el_id), reason))
else:
    forms.alert("Sill height set to {} on {} window(s).".format(
        format_length(sill_ft) or answer.strip(), done))
