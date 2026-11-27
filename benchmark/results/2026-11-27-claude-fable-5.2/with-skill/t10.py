# ==============================================================================
# Answer layout: a pyRevit bundle started from the db.Addin Builder starter
# (scripts/db_new_pyrevit.py --button "Delete Empty Sheets" --kind write).
#
#   MyTools.extension/
#     lib/dbcompat.py                         (starter file, unchanged, not used by this button)
#     MyTools.tab/Tools.panel/Delete Empty Sheets.pushbutton/
#       bundle.yaml                           (below)
#       script.py                             (below)
#       icon.png, icon.dark.png               (starter icons, unchanged)
#
# Assumptions (nobody was available to ask):
#   - Engine: IronPython 2.7, the pyRevit default. No f-strings, no type hints.
#   - Revit years: 2021 to the newest release. No year-specific member is used
#     (no element id numbers, no units), so no compatibility branch is needed.
#   - Window: the standard modal pyRevit list with tick boxes. Nothing modeless.
#   - "No views placed" = no viewport on the sheet (Sheet.GetAllPlacedViews is empty)
#     AND no schedule placed on it. Schedules are not viewports, so a sheet holding
#     only a schedule would otherwise look empty and be offered for deletion.
#     The revision schedule inside a title block does not count as a placed view.
#   - Placeholder sheets (rows that exist only in a sheet list) are left out:
#     they can never hold views, so "empty" says nothing about them.
#   - Scope: if sheets are selected in the Project Browser, only those are checked;
#     otherwise every sheet in the model. The scope is shown in the list title.
#   - Nothing is ticked when the list opens. Deleting is the user's choice per sheet.
#
# Verified: safety check script run (result in the reply). NOT run inside Revit.
# Card status for everything used here is "From docs".
# Check in Revit (2 minutes, on a copy of the model):
#   1. Make two new sheets with nothing on them, and keep one sheet that has a view.
#   2. Click the button. The two new sheets are listed; the sheet with a view is not.
#   3. Tick one, press the list's button, answer Yes. The result says "Deleted: 1".
#   4. The Undo dropdown shows one entry "Delete empty sheets"; one Ctrl+Z brings the sheet back.
# ==============================================================================


# ------------------------------------------------------------------------------
# File: MyTools.extension/MyTools.tab/Tools.panel/Delete Empty Sheets.pushbutton/bundle.yaml
# ------------------------------------------------------------------------------
# title: "Delete Empty\nSheets"
# tooltip: "Lists sheets with no views or schedules placed, lets you tick some, and deletes the ticked ones. Uses the sheets selected in the Project Browser, or all sheets when none are selected. One undo step."
# min_revit_version: 2021


# ------------------------------------------------------------------------------
# File: MyTools.extension/MyTools.tab/Tools.panel/Delete Empty Sheets.pushbutton/script.py
# ------------------------------------------------------------------------------
# -*- coding: utf-8 -*-
"""Lists sheets with no views or schedules placed, lets you tick some, and
deletes the ticked ones. One undo step. Reports what was deleted and skipped."""
# Started from the db.Addin Builder starter. Engine: IronPython 2.7 (pyRevit default).

from pyrevit import revit, DB, forms, script

TOOL_TITLE = "Delete Empty Sheets"

doc = revit.doc
uidoc = revit.uidoc
output = script.get_output()
logger = script.get_logger()


class WarningCollector(DB.IFailuresPreprocessor):
    """Keeps Revit warnings out of the user's way during the delete and records
    them for the result. Errors are left alone: Revit shows them, the user decides."""

    def __init__(self):
        self.warnings = []

    def PreprocessFailures(self, accessor):
        for failure in accessor.GetFailureMessages():
            if failure.GetSeverity() == DB.FailureSeverity.Warning:
                self.warnings.append(failure.GetDescriptionText())
                accessor.DeleteWarning(failure)
        return DB.FailureProcessingResult.Continue


def sheet_label(sheet):
    return "{} - {}".format(sheet.SheetNumber, sheet.Name)


def get_candidate_sheets():
    """Sheets selected in the Project Browser, or every sheet when none are selected."""
    selected = [el for el in revit.get_selection().elements
                if isinstance(el, DB.ViewSheet)]
    if selected:
        return selected, "{} selected sheet(s)".format(len(selected))
    sheets = list(DB.FilteredElementCollector(doc)
                  .OfClass(DB.ViewSheet)
                  .WhereElementIsNotElementType())
    return sheets, "all {} sheet(s) in the model".format(len(sheets))


def sheets_holding_schedules():
    """Ids of sheets that have a schedule placed on them.
    The revision schedule that lives inside a title block is not counted."""
    owner_ids = set()
    instances = DB.FilteredElementCollector(doc).OfClass(DB.ScheduleSheetInstance)
    for inst in instances:
        if not inst.IsTitleblockRevisionSchedule:
            owner_ids.add(inst.OwnerViewId)
    return owner_ids


def find_empty_sheets(sheets):
    with_schedules = sheets_holding_schedules()
    empty = []
    for sheet in sheets:
        if sheet.IsPlaceholder:
            continue
        if sheet.GetAllPlacedViews().Count > 0:
            continue
        if sheet.Id in with_schedules:
            continue
        empty.append(sheet)
    return sorted(empty, key=lambda s: s.SheetNumber)


def why_not_deletable(sheet_id):
    """A reason this sheet must be skipped, or None when it can be deleted."""
    active = uidoc.ActiveView
    if active is not None and active.Id == sheet_id:
        return "It is the active view. Open another view and run again"
    if doc.IsWorkshared:
        status = DB.WorksharingUtils.GetCheckoutStatus(doc, sheet_id)
        if status == DB.CheckoutStatus.OwnedByOtherUser:
            owner = DB.WorksharingUtils.GetWorksharingTooltipInfo(doc, sheet_id).Owner
            return "Owned by {}".format(owner)
        updates = DB.WorksharingUtils.GetModelUpdatesStatus(doc, sheet_id)
        if updates in (DB.ModelUpdatesStatus.UpdatedInCentral,
                       DB.ModelUpdatesStatus.DeletedInCentral):
            return "Changed in central. Reload Latest first"
    return None


# ---- 1. Read: find the empty sheets (no transaction needed) -------------------
candidates, scope = get_candidate_sheets()
empty_sheets = find_empty_sheets(candidates)

if not empty_sheets:
    forms.alert(
        "No empty sheets found.\n\nChecked {}. Every one has at least one view "
        "or schedule placed (placeholder sheets are not checked).".format(scope),
        title=TOOL_TITLE, exitscript=True)

# Keep ids and labels only; elements are fetched again when needed.
label_to_id = {}
labels = []
for sheet in empty_sheets:
    label = sheet_label(sheet)
    label_to_id[label] = sheet.Id
    labels.append(label)

# ---- 2. Let the user tick sheets ----------------------------------------------
picked = forms.SelectFromList.show(
    labels,
    title="{} empty sheet(s) in {} - tick the ones to delete".format(len(labels), scope),
    multiselect=True)

if not picked:
    script.exit()       # Cancel, Esc, or nothing ticked: the model is untouched.

# ---- 3. Split into what can be deleted and what must be skipped ---------------
to_delete = []          # (label, ElementId)
skipped = []            # (label, ElementId, reason) - these sheets still exist
for label in picked:
    sheet_id = label_to_id[label]
    reason = why_not_deletable(sheet_id)
    if reason:
        skipped.append((label, sheet_id, reason))
    else:
        to_delete.append((label, sheet_id))

if not to_delete:
    forms.alert(
        "None of the {} ticked sheet(s) can be deleted now:\n\n{}".format(
            len(skipped),
            "\n".join("{}: {}".format(lbl, why) for lbl, _, why in skipped[:15])),
        title=TOOL_TITLE, exitscript=True)

# ---- 4. Confirm: deleting is the kind of change worth one question ------------
question = ("Delete {} sheet(s)?\n\nTheir title blocks and any annotation drawn "
            "on them are deleted too.".format(len(to_delete)))
if skipped:
    question += ("\n\n{} ticked sheet(s) will be skipped. The reasons are listed "
                 "afterwards.".format(len(skipped)))
question += "\n\nOne Ctrl+Z brings them all back."
if not forms.alert(question, title=TOOL_TITLE, yes=True, no=True):
    script.exit()

# ---- 5. Write: one transaction = one Undo entry -------------------------------
deleted = []            # labels only; the elements no longer exist
cancelled = False
collector = WarningCollector()
total = len(to_delete)

t = DB.Transaction(doc, "Delete empty sheets")
t.Start()
options = t.GetFailureHandlingOptions()
options.SetFailuresPreprocessor(collector)
t.SetFailureHandlingOptions(options)

try:
    with forms.ProgressBar(title="Deleting sheets ({value} of {max_value})",
                           cancellable=True) as pb:
        for i, (label, sheet_id) in enumerate(to_delete):
            if pb.cancelled:
                cancelled = True
                break
            try:
                doc.Delete(sheet_id)
                deleted.append(label)
            except Exception as err:
                # The checks above are a snapshot; Revit can still refuse one sheet.
                logger.debug("Delete failed for %s: %s", label, err)
                skipped.append((label, sheet_id,
                                "Revit refused to delete it (is it the only open view?)"))
            pb.update_progress(i + 1, total)
except Exception:
    # Anything unexpected: leave the model exactly as it was, then let pyRevit log it.
    if t.HasStarted() and not t.HasEnded():
        t.RollBack()
    raise

if cancelled:
    t.RollBack()
    forms.alert("Cancelled. No sheets were deleted.", title=TOOL_TITLE, exitscript=True)

if t.Commit() != DB.TransactionStatus.Committed:
    forms.alert(
        "Revit did not accept the change, so no sheets were deleted.\n\n"
        "Read the Revit message that appeared, fix what it names, and run again.",
        title=TOOL_TITLE, exitscript=True)

# ---- 6. Result: what changed, what was skipped and why ------------------------
output.print_md("## {}".format(TOOL_TITLE))
output.print_md("**Deleted:** {}  |  **Skipped:** {}  |  **Warnings:** {}  |  Scope: {}".format(
    len(deleted), len(skipped), len(collector.warnings), scope))

if deleted:
    output.print_table(
        table_data=[[label] for label in deleted],
        columns=["Deleted sheet"],
        title="Deleted sheets")

if skipped:
    output.print_table(
        table_data=[[output.linkify(sheet_id, title=label), reason]
                    for label, sheet_id, reason in skipped],
        columns=["Sheet (still in the model)", "Why skipped"],
        title="Skipped sheets")

if collector.warnings:
    counts = {}
    for text in collector.warnings:
        counts[text] = counts.get(text, 0) + 1
    output.print_table(
        table_data=[[text, n] for text, n in sorted(counts.items())],
        columns=["Revit warning", "Times"],
        title="Warnings")

output.print_md("One Ctrl+Z undoes this whole change.")
