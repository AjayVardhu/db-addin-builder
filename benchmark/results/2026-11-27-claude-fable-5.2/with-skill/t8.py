# ======================================================================================
# FILE: MyTools.extension/MyTools.tab/Tools.panel/Copy Number to Legacy No.pushbutton/script.py
# ======================================================================================
# -*- coding: utf-8 -*-
"""Copies Number into the text parameter 'Legacy No' on Rooms and Spaces.
Uses the selected Rooms/Spaces, or the whole model. One undo step. Reports what was skipped."""
# Built from the db.Addin Builder pyRevit write starter (scripts/db_new_pyrevit.py --kind write).
#
# Assumptions (nobody was available to ask):
# - Engine: IronPython 2.7 (pyRevit default). No f-strings, no type hints.
# - Revit 2021 to the newest release. The only year difference used (element id as a
#   number) lives in lib/dbcompat.py.
# - "Legacy No" already exists as a TEXT instance parameter (project or shared) bound to
#   the Rooms and Spaces categories. This tool does not create it; if it is missing the
#   tool says so and changes nothing.
# - "Rooms and spaces in the model" means this model only: placed, unplaced and
#   not-enclosed ones in every phase. Rooms and Spaces in linked models cannot be
#   written to and are not included.
# - The request names the whole model as scope, so that is the default. If Rooms or
#   Spaces are selected, the tool asks which scope to use rather than ignore the selection.
# - An existing, different "Legacy No" value is overwritten (the confirm dialog says how
#   many). Elements whose "Legacy No" already equals Number are left alone.
# - Cancel during the run rolls everything back: no element is changed.
#
# Verified: read against the skill cards and passed scripts/db_check.py. NOT run in Revit.
# Shortest in-Revit check: on a copy of the model, run it, confirm; the Undo list shows
# one entry "Copy Number to Legacy No"; one Ctrl+Z restores every value.

import io
from collections import OrderedDict

from System.Collections.Generic import List

from pyrevit import revit, DB, forms, script

import dbcompat   # lib/dbcompat.py of this extension

TOOL_TITLE = "Copy Number to Legacy No"
TARGET_PARAM = "Legacy No"
PROGRESS_STEP = 50     # repaint the progress bar every 50 elements, not on each one

doc = revit.doc
output = script.get_output()
logger = script.get_logger()

CATEGORY_NAMES = {
    DB.BuiltInCategory.OST_Rooms: "Room",
    DB.BuiltInCategory.OST_MEPSpaces: "Space",
}


def bic_filter():
    cats = List[DB.BuiltInCategory]()
    for bic in CATEGORY_NAMES:
        cats.Add(bic)
    return DB.ElementMulticategoryFilter(cats)


def kind_of(el):
    """'Room' or 'Space', for messages."""
    if isinstance(el, DB.Architecture.Room):
        return "Room"
    return "Space"


def all_rooms_and_spaces():
    """Every Room and Space in this model, found with a category filter (fast)."""
    collector = DB.FilteredElementCollector(doc).WherePasses(bic_filter())
    return list(collector.WhereElementIsNotElementType())


def get_targets():
    """Whole model by default (as requested). A selection of Rooms/Spaces is offered first."""
    in_model = all_rooms_and_spaces()
    if not in_model:
        forms.alert("This model has no Rooms or Spaces. Nothing was changed.",
                    title=TOOL_TITLE, exitscript=True)

    selected = list(revit.get_selection().elements)
    wanted = [el for el in selected
              if isinstance(el, (DB.Architecture.Room, DB.Mechanical.Space))]
    if not wanted:
        return in_model, "whole model", len(selected)

    use_selection = "Selected Rooms and Spaces ({})".format(len(wanted))
    use_model = "Whole model ({})".format(len(in_model))
    choice = forms.CommandSwitchWindow.show(
        [use_model, use_selection],
        message="Copy Number to '{}' on:".format(TARGET_PARAM))
    if not choice:
        script.exit()
    if choice == use_selection:
        return wanted, "selection", len(selected) - len(wanted)
    return in_model, "whole model", 0


def split_editable(elements):
    """Read and validate everything before the transaction starts.

    Returns (to_write, unchanged_count, skipped) where to_write holds
    (element, parameter, number) and skipped holds (element, reason)."""
    to_write, skipped = [], []
    unchanged = 0
    workshared = doc.IsWorkshared
    for el in elements:
        number_param = el.get_Parameter(DB.BuiltInParameter.ROOM_NUMBER)
        if number_param is None:
            skipped.append((el, "Has no Number parameter"))
            continue
        number = number_param.AsString() or ""

        param = el.LookupParameter(TARGET_PARAM)
        if param is None:
            skipped.append((el, "No '{}' parameter on this {}".format(TARGET_PARAM, kind_of(el))))
            continue
        if param.StorageType != DB.StorageType.String:
            skipped.append((el, "'{}' is not a text parameter".format(TARGET_PARAM)))
            continue
        if (param.AsString() or "") == number:
            unchanged += 1
            continue
        if param.IsReadOnly:
            skipped.append((el, "'{}' is read-only".format(TARGET_PARAM)))
            continue

        if workshared:
            status = DB.WorksharingUtils.GetCheckoutStatus(doc, el.Id)
            if status == DB.CheckoutStatus.OwnedByOtherUser:
                owner = DB.WorksharingUtils.GetWorksharingTooltipInfo(doc, el.Id).Owner
                skipped.append((el, "Owned by {}".format(owner)))
                continue
            updates = DB.WorksharingUtils.GetModelUpdatesStatus(doc, el.Id)
            if updates in (DB.ModelUpdatesStatus.UpdatedInCentral,
                           DB.ModelUpdatesStatus.DeletedInCentral):
                skipped.append((el, "Changed in central - Reload Latest first"))
                continue

        to_write.append((el, param, number))
    return to_write, unchanged, skipped


def group_counts(texts):
    counts = OrderedDict()
    for text in texts:
        counts[text] = counts.get(text, 0) + 1
    return counts


class WarningCollector(DB.IFailuresPreprocessor):
    """Keeps Revit warnings out of the user's way during the batch, and records them."""

    def __init__(self):
        self.warnings = []

    def PreprocessFailures(self, accessor):
        for failure in accessor.GetFailureMessages():
            if failure.GetSeverity() == DB.FailureSeverity.Warning:
                self.warnings.append(failure.GetDescriptionText())
                accessor.DeleteWarning(failure)
            # Errors are left alone on purpose: Revit shows them and the user decides.
        return DB.FailureProcessingResult.Continue


def export_skipped(skipped):
    path = forms.save_file(file_ext="csv", default_name="Legacy No - skipped")
    if not path:
        return
    try:
        with io.open(path, "w", encoding="utf-8-sig") as f:
            f.write(u"Element Id,Category,Number,Why skipped\n")
            for el, reason in skipped:
                number_param = el.get_Parameter(DB.BuiltInParameter.ROOM_NUMBER)
                number = (number_param.AsString() or "") if number_param else ""
                row = [unicode(dbcompat.id_value(el.Id)), unicode(kind_of(el)),
                       unicode(number), unicode(reason)]
                f.write(u",".join(u'"{}"'.format(v.replace(u'"', u'""')) for v in row) + u"\n")
        output.print_md("Skipped list saved to `{}`".format(path))
    except (IOError, OSError) as err:
        logger.debug("CSV export failed: %s", err)
        forms.alert("The list could not be saved to:\n{}\n\n"
                    "Close the file if it is open in Excel, or pick another folder, "
                    "and run the export again.".format(path), title=TOOL_TITLE)


# ---------------------------------------------------------------- read and validate
elements, scope, ignored = get_targets()
to_write, unchanged, skipped = split_editable(elements)

rooms = sum(1 for el in elements if kind_of(el) == "Room")
spaces = len(elements) - rooms

missing = [el for el, reason in skipped if reason.startswith("No '")]
if len(missing) == len(elements):
    forms.alert(
        "None of the {} Rooms and Spaces has a '{}' parameter. Nothing was changed.\n\n"
        "Add it first: Manage > Project Parameters > add a Text instance parameter named "
        "'{}' for the categories Rooms and Spaces. Then run this tool again.".format(
            len(elements), TARGET_PARAM, TARGET_PARAM),
        title=TOOL_TITLE, exitscript=True)

if not to_write:
    message = "Nothing to change in the {} ({} Rooms, {} Spaces).\n\n".format(scope, rooms, spaces)
    message += "{} already have '{}' equal to Number.".format(unchanged, TARGET_PARAM)
    if skipped:
        message += "\n{} cannot be changed:".format(len(skipped))
        for reason, count in group_counts(r for _, r in skipped).items():
            message += "\n  - {}: {}".format(reason, count)
    forms.alert(message, title=TOOL_TITLE, exitscript=True)

# ---------------------------------------------------------------- confirm (large write)
overwrite = sum(1 for _, param, _ in to_write if (param.AsString() or ""))
question = "Copy Number to '{}' on {} of {} Rooms and Spaces in the {}?".format(
    TARGET_PARAM, len(to_write), len(elements), scope)
question += "\n\nIn scope: {} Rooms, {} Spaces.".format(rooms, spaces)
if ignored:
    question += "\n{} selected element(s) are not Rooms or Spaces and are ignored.".format(ignored)
if unchanged:
    question += "\n{} already match and will be left alone.".format(unchanged)
if overwrite:
    question += "\n{} have a different '{}' value that will be overwritten.".format(
        overwrite, TARGET_PARAM)
if skipped:
    question += "\n\n{} will be skipped:".format(len(skipped))
    for reason, count in group_counts(r for _, r in skipped).items():
        question += "\n  - {}: {}".format(reason, count)
question += "\n\nOne Ctrl+Z undoes the whole change."
if not forms.alert(question, title=TOOL_TITLE, yes=True, no=True):
    script.exit()

# ---------------------------------------------------------------- write: one undo step
# The DB.Transaction is created here (not revit.Transaction) because the failure
# options need the transaction object, and Cancel must be able to roll back.
collector = WarningCollector()
changed = 0
cancelled = False
failed = False
committed = False
total = len(to_write)

t = DB.Transaction(doc, "Copy Number to Legacy No")
t.Start()
try:
    options = t.GetFailureHandlingOptions()
    options.SetFailuresPreprocessor(collector)
    t.SetFailureHandlingOptions(options)

    with forms.ProgressBar(title="Copying Number to Legacy No ({value} of {max_value})",
                           cancellable=True) as pb:
        for i, (el, param, number) in enumerate(to_write):
            if pb.cancelled:
                cancelled = True
                break
            try:
                if param.Set(number):
                    changed += 1
                else:
                    skipped.append((el, "Revit refused the value"))
            except Exception as err:       # one element must not stop the other 5,000
                logger.debug("Write failed on %s: %s", el.Id, err)
                skipped.append((el, "Could not be edited (borrowed or locked since the check)"))
            if (i + 1) % PROGRESS_STEP == 0 or i + 1 == total:
                pb.update_progress(i + 1, total)

    if cancelled:
        t.RollBack()
    else:
        committed = t.Commit() == DB.TransactionStatus.Committed
except Exception as err:
    failed = True
    logger.debug("Run failed: %s", err)    # details go to the log, not to the user
finally:
    if t.HasStarted() and not t.HasEnded():
        t.RollBack()

# ---------------------------------------------------------------- result
output.print_md("## {}".format(TOOL_TITLE))
if cancelled:
    output.print_md("**Cancelled. No Rooms or Spaces were changed.**")
    forms.alert("Cancelled. No Rooms or Spaces were changed.", title=TOOL_TITLE, exitscript=True)
if failed or not committed:
    output.print_md("**Not completed. Revit rolled the change back: "
                    "no Rooms or Spaces were changed.**")
    forms.alert("The change could not be completed, so Revit rolled it back. "
                "No Rooms or Spaces were changed.\n\n"
                "If the model is workshared, Reload Latest and run the tool again.",
                title=TOOL_TITLE, exitscript=True)

output.print_md(
    "**Changed:** {}  |  **Already matching:** {}  |  **Skipped:** {}  |  "
    "**Warnings:** {}  |  Scope: {} ({} Rooms, {} Spaces)".format(
        changed, unchanged, len(skipped), len(collector.warnings), scope, rooms, spaces))

if collector.warnings:
    output.print_table(
        table_data=[[text, count] for text, count in group_counts(collector.warnings).items()],
        columns=["Revit warning", "Count"],
        title="Warnings (still listed in Manage > Review Warnings)")

if skipped:
    output.print_table(
        table_data=[[reason, count]
                    for reason, count in group_counts(r for _, r in skipped).items()],
        columns=["Why skipped", "Count"],
        title="Skipped - summary")
    output.print_table(
        table_data=[[output.linkify(el.Id), kind_of(el), reason] for el, reason in skipped],
        columns=["Element", "Category", "Why skipped"],
        title="Skipped Rooms and Spaces")

output.print_md("One Ctrl+Z undoes this whole change.")

if len(skipped) > 20 and forms.alert(
        "{} Rooms and Spaces were skipped. Save the list as a CSV file?".format(len(skipped)),
        title=TOOL_TITLE, yes=True, no=True):
    export_skipped(skipped)


# ======================================================================================
# FILE: MyTools.extension/MyTools.tab/Tools.panel/Copy Number to Legacy No.pushbutton/bundle.yaml
# ======================================================================================
# title: "Copy Number\nto Legacy No"
# tooltip: "Copies Number into the text parameter 'Legacy No' on Rooms and Spaces. Works on the whole model; if Rooms or Spaces are selected it asks which to use. One undo step. Reports what was skipped."
# min_revit_version: 2021
#
# (icon.png and icon.dark.png, 32 x 32 px, sit beside script.py; the starter script
#  scripts/db_new_pyrevit.py generates both.)


# ======================================================================================
# FILE: MyTools.extension/lib/dbcompat.py
# ======================================================================================
# # -*- coding: utf-8 -*-
# """Differences between Revit years, kept in one place. From db.Addin Builder."""
# from pyrevit import HOST_APP
#
#
# def id_value(element_id):
#     """Element id as a number, in any Revit year."""
#     if HOST_APP.is_newer_than(2023):
#         return element_id.Value
#     return element_id.IntegerValue
