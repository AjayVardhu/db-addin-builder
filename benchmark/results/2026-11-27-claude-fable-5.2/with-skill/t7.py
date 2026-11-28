# file: MyTools.extension/MyTools.tab/Tools.panel/Mark Doors Checked.pushbutton/script.py
# -*- coding: utf-8 -*-
"""Sets the Comments parameter to "CHECKED" on every door in the model.
Nothing needs to be selected. Doors owned by other users are skipped and listed."""
# Built from the db.Addin Builder pyRevit write starter (scripts/db_new_pyrevit.py --kind write).
#
# Assumptions (nobody was available to ask):
# - Engine: IronPython 2.7, the pyRevit default (no "#! python3" line).
# - Revit 2021 or newer. No API member used here differs between those years.
# - "Every door" means every door instance in the whole model, not only the
#   selection or the active view. Because that is whole-model scope, the tool
#   shows the count and asks before writing.
# - "Comments" is the built-in instance Comments parameter. It is read by its
#   built-in id, so the tool also works in non-English Revit.
# - Doors that already say CHECKED are left alone, so they are not borrowed
#   from central for no reason.
# - Cancel during the run rolls everything back (the model is left unchanged).

from pyrevit import revit, DB, forms, script

TOOL_TITLE = "Mark Doors Checked"
NEW_VALUE = "CHECKED"
COMMENTS = DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS
PROGRESS_STEP = 25          # repaint the progress bar every 25 doors, not on each one

doc = revit.doc
output = script.get_output()
logger = script.get_logger()


def get_doors():
    """Every door instance in the model (types excluded)."""
    return list(DB.FilteredElementCollector(doc)
                .OfCategory(DB.BuiltInCategory.OST_Doors)
                .WhereElementIsNotElementType())


def worksharing_block(el):
    """Reason this door cannot be edited in a workshared model, or None."""
    if not doc.IsWorkshared:
        return None
    if DB.WorksharingUtils.GetCheckoutStatus(doc, el.Id) == DB.CheckoutStatus.OwnedByOtherUser:
        owner = DB.WorksharingUtils.GetWorksharingTooltipInfo(doc, el.Id).Owner
        return "Owned by {}".format(owner)
    updates = DB.WorksharingUtils.GetModelUpdatesStatus(doc, el.Id)
    if updates == DB.ModelUpdatesStatus.UpdatedInCentral:
        return "Changed in central - Reload Latest first"
    if updates == DB.ModelUpdatesStatus.DeletedInCentral:
        return "Deleted in central - Reload Latest first"
    return None


def split_doors(doors):
    """Sort doors into: to write, already done, and skipped with a reason."""
    editable, already, skipped = [], 0, []
    for el in doors:
        param = el.get_Parameter(COMMENTS)
        if param is None:
            skipped.append((el.Id, "No Comments parameter"))
        elif param.IsReadOnly:
            skipped.append((el.Id, "Comments is read-only"))
        elif param.AsString() == NEW_VALUE:
            already += 1
        else:
            reason = worksharing_block(el)
            if reason:
                skipped.append((el.Id, reason))
            else:
                editable.append(el.Id)      # keep ids, re-fetch when writing
    return editable, already, skipped


def report(changed, already, skipped, note):
    output.print_md("## {}".format(TOOL_TITLE))
    output.print_md("**Changed:** {}  |  **Already {}:** {}  |  **Skipped:** {}  |  "
                    "Scope: every door in the model".format(
                        changed, NEW_VALUE, already, len(skipped)))
    if note:
        output.print_md(note)
    if skipped:
        counts = {}
        for _, reason in skipped:
            counts[reason] = counts.get(reason, 0) + 1
        for reason in sorted(counts):
            output.print_md("- {}: {}".format(reason, counts[reason]))
        output.print_table(
            table_data=[[output.linkify(eid), reason] for eid, reason in skipped],
            columns=["Door", "Why skipped"],
            title="Skipped doors")


# ---- read and check first, before any transaction -------------------------
doors = get_doors()
if not doors:
    forms.alert("This model has no doors. Nothing was changed.",
                title=TOOL_TITLE, exitscript=True)

editable, already, skipped = split_doors(doors)

if not editable:
    forms.alert(
        "Nothing to change.\n\n{} door(s) in the model: {} already say {}, {} cannot "
        "be edited. The reasons are listed in the output window.".format(
            len(doors), already, NEW_VALUE, len(skipped)),
        title=TOOL_TITLE)
    report(0, already, skipped, "No doors were changed.")
    script.exit()

question = "Set Comments to '{}' on {} door(s) in the whole model?".format(
    NEW_VALUE, len(editable))
if already:
    question += "\n\n{} door(s) already say {} and will be left alone.".format(already, NEW_VALUE)
if skipped:
    question += ("\n\n{} door(s) will be skipped (owned by other users, changed in "
                 "central, or not editable). They are listed afterwards.".format(len(skipped)))
if not forms.alert(question, title=TOOL_TITLE, yes=True, no=True):
    script.exit()

# ---- one transaction = one Undo entry --------------------------------------
# DB.Transaction is created directly (not "with revit.Transaction") so that
# Cancel can roll the whole run back.
changed = 0
cancelled = False
total = len(editable)

t = DB.Transaction(doc, "Set door Comments to CHECKED")
t.Start()
try:
    with forms.ProgressBar(title="Marking doors ({value} of {max_value})",
                           cancellable=True) as pb:
        for i, eid in enumerate(editable):
            if pb.cancelled:
                cancelled = True
                break
            try:
                el = doc.GetElement(eid)
                if el.get_Parameter(COMMENTS).Set(NEW_VALUE):
                    changed += 1
                else:
                    skipped.append((eid, "Revit refused the value"))
            except Exception as write_err:
                # The ownership check is a snapshot; someone may have taken the
                # door since. Details go to the log, not to the user.
                logger.debug("Door %s: %s", eid, write_err)
                skipped.append((eid, "Could not be edited (taken by another user "
                                     "or changed since the check)"))
            if (i + 1) % PROGRESS_STEP == 0 or i + 1 == total:
                pb.update_progress(i + 1, total)
except Exception as run_err:
    if t.HasStarted() and not t.HasEnded():
        t.RollBack()
    logger.debug("Run stopped: %s", run_err)
    forms.alert("The run stopped unexpectedly. No doors were changed.\n\n"
                "Try Reload Latest and run the tool again.",
                title=TOOL_TITLE, exitscript=True)

if cancelled:
    t.RollBack()
    forms.alert("Cancelled. No doors were changed.", title=TOOL_TITLE)
    script.exit()

if t.Commit() != DB.TransactionStatus.Committed:
    forms.alert("Revit rolled the change back. No doors were changed.\n\n"
                "Check any Revit message that appeared, then run the tool again.",
                title=TOOL_TITLE)
    script.exit()

note = "One Ctrl+Z undoes this whole change."
if doc.IsWorkshared and changed:
    note += " Synchronize with Central to publish it and release the doors you borrowed."
report(changed, already, skipped, note)

# Verified: db_check.py safety check only (see result below). Not run inside Revit.
# In-Revit check (2 minutes): run on a workshared model where another user has
# edited one door without syncing. Expect: the question names 1 skipped door,
# the result lists it with that user's name, all other doors read CHECKED, the
# Undo list has one entry "Set door Comments to CHECKED", and one Ctrl+Z
# restores every door.


# file: MyTools.extension/MyTools.tab/Tools.panel/Mark Doors Checked.pushbutton/bundle.yaml
# (YAML content, shown as comments so this single file stays valid Python)
#
# title: "Mark Doors\nChecked"
# tooltip: >-
#   Sets Comments to "CHECKED" on every door in the model. Nothing needs to be
#   selected. Doors owned by other users are skipped and listed.
# author: ""
# min_revit_version: 2021
#
# Also in the generated extension, unchanged from the starter: icon.png,
# icon.dark.png, and lib/dbcompat.py (not imported by this script).
