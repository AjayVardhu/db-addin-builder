# File: AV.extension/AV.tab/Windows.panel/Set Sill Height.pushbutton/script.py
# -*- coding: utf-8 -*-
"""Set the Sill Height of the selected windows.
Select windows first, then click. You type the height in the project's own length unit."""
# Built on the db.Addin Builder write starter (assets/pyrevit/write_script.py).
#
# Assumptions (nobody was available to ask):
# - Engine: IronPython 2.7, the pyRevit default (no "#! python3" line).
# - Revit 2021 or newer. Every API call below is the same from 2021 onward, so no
#   per-year compatibility helper is needed.
# - "Sill height" is Revit's built-in instance parameter Sill Height
#   (INSTANCE_SILL_HEIGHT_PARAM), not a shared or type parameter.
# - With nothing selected the tool offers the windows visible in the active view
#   instead of stopping. Answer No to leave the model untouched.
# - Selections are small (well under ~200 windows), so there is no progress bar.
#
# Verified: read against the skill's cards and its safety check only. NOT run in Revit.
# Check in Revit (2 minutes): metric project, select 3 windows and 1 wall, run, type 900.
#   Expect: "1 ignored", all 3 windows show Sill Height 900 mm, the Undo list has one
#   entry "Set window Sill Height", and one Ctrl+Z restores all three.
#   Then switch Project Units to feet and inches and enter 3' 0".
# One member to confirm in your pyRevit/Revit: DB.LabelUtils.GetLabelForUnit (used only
# for the unit name in the prompt; the script falls back to no unit name if it is absent).

import clr
from System import Double
from pyrevit import revit, DB, forms, script

TOOL_TITLE = "Set Sill Height"
SILL_PARAM = DB.BuiltInParameter.INSTANCE_SILL_HEIGHT_PARAM

doc = revit.doc
output = script.get_output()
logger = script.get_logger()
units = doc.GetUnits()


class WarningCollector(DB.IFailuresPreprocessor):
    """Collects Revit warnings so they are reported once at the end, not as repeated dialogs.
    Errors are left alone on purpose: Revit shows them and the user decides."""

    def __init__(self):
        self.warnings = []

    def PreprocessFailures(self, accessor):
        for failure in accessor.GetFailureMessages():
            if failure.GetSeverity() == DB.FailureSeverity.Warning:
                self.warnings.append(failure.GetDescriptionText())
                accessor.DeleteWarning(failure)
        return DB.FailureProcessingResult.Continue


def format_length(internal_feet):
    """Internal feet -> text exactly as this project shows lengths."""
    return DB.UnitFormatUtils.Format(units, DB.SpecTypeId.Length, internal_feet, False)


def unit_label():
    """Name of the project's length unit, for the prompt. Empty if it cannot be read."""
    try:
        unit_id = units.GetFormatOptions(DB.SpecTypeId.Length).GetUnitTypeId()
        return DB.LabelUtils.GetLabelForUnit(unit_id)
    except Exception:
        return ""


def parse_length(text):
    """Text typed in project units (1500, 1,5 m, 3' 6") -> internal feet, or None.
    Revit does the parsing, so the project's units and number format are respected."""
    parsed = clr.Reference[Double]()
    if DB.UnitFormatUtils.TryParse(units, DB.SpecTypeId.Length, text, parsed):
        return parsed.Value
    return None


def is_window(el):
    return (isinstance(el, DB.FamilyInstance)
            and el.Category is not None
            and el.Category.Id == DB.ElementId(DB.BuiltInCategory.OST_Windows))


def get_targets():
    """Windows from the selection. With no selection, offer the active view and say so."""
    selected = list(revit.get_selection().elements)
    if selected:
        windows = [el for el in selected if is_window(el)]
        return windows, len(selected) - len(windows), "selection"
    use_view = forms.alert(
        "Nothing is selected.\n\nUse every window visible in the active view instead?",
        title=TOOL_TITLE, yes=True, no=True)
    if not use_view:
        script.exit()
    collector = DB.FilteredElementCollector(doc, doc.ActiveView.Id)
    windows = list(collector.OfCategory(DB.BuiltInCategory.OST_Windows)
                   .WhereElementIsNotElementType())
    return [el for el in windows if is_window(el)], 0, "active view"


def split_editable(windows):
    """Separate what can be written from what must be skipped, with a reason for each."""
    editable, skipped = [], []
    for el in windows:
        param = el.get_Parameter(SILL_PARAM)
        if param is None:
            skipped.append((el, "No Sill Height parameter"))
        elif param.IsReadOnly:
            skipped.append((el, "Sill Height is read-only for this window"))
        elif doc.IsWorkshared and DB.WorksharingUtils.GetCheckoutStatus(
                doc, el.Id) == DB.CheckoutStatus.OwnedByOtherUser:
            owner = DB.WorksharingUtils.GetWorksharingTooltipInfo(doc, el.Id).Owner
            skipped.append((el, "Owned by {}".format(owner)))
        else:
            editable.append((el, param))
    return editable, skipped


def ask_sill_height(count, scope, current_text):
    """Ask until Revit can read the value as a length. Cancel leaves the model unchanged."""
    label = unit_label()
    prompt = "Sill Height{} for {} window(s) from the {}.\nCurrent: {}".format(
        " ({})".format(label) if label else "", count, scope, current_text)
    text = current_text if current_text != "varies" else ""
    while True:
        text = forms.ask_for_string(default=text, prompt=prompt, title=TOOL_TITLE)
        if text is None:
            script.exit()
        value = parse_length(text.strip())
        if value is not None:
            return value
        forms.alert(
            "'{}' is not a length Revit can read.\n\nEnter a length the way this project "
            "shows it, for example {}.".format(text, format_length(3.0)),
            title=TOOL_TITLE)


# ---- read and validate before any write ----
windows, ignored, scope = get_targets()
if not windows:
    forms.alert(
        "No windows in the {}. Select one or more windows and run again.".format(scope),
        title=TOOL_TITLE, exitscript=True)

editable, skipped = split_editable(windows)
if not editable:
    reasons = sorted(set(reason for _, reason in skipped))
    forms.alert(
        "None of the {} window(s) can be changed:\n- {}".format(
            len(windows), "\n- ".join(reasons)),
        title=TOOL_TITLE, exitscript=True)

current_values = set(format_length(param.AsDouble()) for _, param in editable)
current_text = current_values.pop() if len(current_values) == 1 else "varies"

new_value = ask_sill_height(len(editable), scope, current_text)
new_text = format_length(new_value)

# Confirm only when something the user may not expect will happen.
if skipped or ignored or scope != "selection":
    question = "Set Sill Height to {} on {} window(s) from the {}?".format(
        new_text, len(editable), scope)
    if ignored:
        question += "\n\n{} selected element(s) are not windows and are ignored.".format(ignored)
    if skipped:
        question += "\n\n{} window(s) will be skipped. The reasons are listed afterwards.".format(
            len(skipped))
    if not forms.alert(question, title=TOOL_TITLE, yes=True, no=True):
        script.exit()

# ---- one transaction = one undo step ----
collector = WarningCollector()
changed = 0
committed = False
t = DB.Transaction(doc, "Set window Sill Height")
t.Start()
try:
    options = t.GetFailureHandlingOptions()
    options.SetFailuresPreprocessor(collector)
    t.SetFailureHandlingOptions(options)
    for el, param in editable:
        try:
            if param.Set(new_value):
                changed += 1
            else:
                skipped.append((el, "Revit refused the value"))
        except Exception as write_error:
            # The ownership check is a snapshot; one failed window must not stop the rest.
            logger.debug("Sill Height write failed on %s: %s", el.Id, write_error)
            skipped.append((el, "Revit could not change this window"))
    committed = t.Commit() == DB.TransactionStatus.Committed
except Exception as run_error:
    logger.debug("Set Sill Height failed: %s", run_error)
finally:
    if t.HasStarted() and not t.HasEnded():
        t.RollBack()

# ---- result ----
output.print_md("## {}".format(TOOL_TITLE))
if not committed:
    output.print_md(
        "**Nothing was changed.** Revit rolled the change back. Check the windows are not "
        "in a group being edited and that {} fits their host walls, then run again.".format(new_text))
else:
    output.print_md(
        "**Changed:** {} window(s) to {}  |  **Skipped:** {}  |  **Ignored (not windows):** {}"
        "  |  Scope: {}".format(changed, new_text, len(skipped), ignored, scope))
    if collector.warnings:
        output.print_table(
            table_data=[[text, collector.warnings.count(text)]
                        for text in sorted(set(collector.warnings))],
            columns=["Revit warning", "Count"],
            title="Warnings (still listed under Manage > Review Warnings)")
    output.print_md("One Ctrl+Z undoes this whole change.")
if skipped:
    output.print_table(
        table_data=[[output.linkify(el.Id), reason] for el, reason in skipped],
        columns=["Window", "Why skipped"],
        title="Skipped windows")


# File: AV.extension/AV.tab/Windows.panel/Set Sill Height.pushbutton/bundle.yaml
# (kept as comments so this single file stays valid Python; remove the leading "# ")
# title: "Set Sill\nHeight"
# tooltip: Sets Sill Height on the selected windows. Select windows first; you type the height in project units.
# author: AV
# min_revit_version: 2021
#
# Also ship icon.png and icon.dark.png (dark ribbon, Revit 2024+) in the same folder.
