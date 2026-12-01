# -*- coding: utf-8 -*-
"""Copy Number into 'Legacy No' for every room and space in the model."""
# Engine: IronPython 2.7 (pyRevit default). No f-strings, no type hints.
#
# Assumptions (nobody could be asked):
# - Scope is the WHOLE MODEL, because the request says all 5,000+ rooms and spaces. A confirmation
#   with counts is shown before anything is written.
# - "Legacy No" is a TEXT project (or shared) parameter already bound to both Rooms and Spaces.
#   The script does not create it. It is found by name, because it is a project parameter
#   (Revit only translates its own built-in names). If you use a shared parameter, swap
#   LEGACY_NAME for its GUID lookup.
# - "Number" is the built-in ROOM_NUMBER parameter. Rooms and Spaces both use it. It is read by
#   BuiltInParameter so it works in any Revit language.
# - Rooms that are unplaced or not enclosed are still rooms in the model, so they are included.
#   Elements with an empty Number are skipped and listed.
# - Elements already holding the same value are skipped (no needless writes, no edit-ownership
#   requests on a workshared model).
# - Group members, secondary design options and demolished elements are NOT skipped: the job
#   says all. They are counted in the report so the total can be compared with a schedule.
# - Linked models are not searched (a link cannot be edited from the host); the count is reported.
# - One transaction = one Ctrl+Z. Cancel in the progress bar rolls everything back.
# Check in Revit: run on a disposable copy of the model, see the VERIFY notes at the bottom.

from System.Collections.Generic import List
from pyrevit import revit, DB, HOST_APP, forms, script

TOOL_TITLE = "Copy Number to Legacy No"
LEGACY_NAME = "Legacy No"                      # text parameter, bound to Rooms and Spaces
SOURCE = DB.BuiltInParameter.ROOM_NUMBER       # "Number" on rooms and spaces
PROGRESS_STEP = 50                             # repaint the bar every 50 elements, not every one
MAX_LISTED = 200                               # rows shown in the skipped table (all are counted)

doc = revit.doc
output = script.get_output()

INVALID = DB.ElementId.InvalidElementId


def id_value(element_id):
    """Element id as a number, in any Revit year."""
    if HOST_APP.is_newer_than(2023):
        return element_id.Value
    return element_id.IntegerValue


def collect():
    """All rooms and spaces of this model, as (element, kind) pairs.
    Category filters are quick filters, so 5,000 elements load fast."""
    found = []
    for bic, kind in ((DB.BuiltInCategory.OST_Rooms, "Room"),
                      (DB.BuiltInCategory.OST_MEPSpaces, "Space")):
        collector = (DB.FilteredElementCollector(doc)
                     .OfCategory(bic)
                     .WhereElementIsNotElementType())
        for el in collector:
            found.append((el, kind))
    return found


def worksharing_reason(el_id):
    """Why a workshared element cannot be edited now, or None if it can."""
    if DB.WorksharingUtils.GetCheckoutStatus(doc, el_id) == DB.CheckoutStatus.OwnedByOtherUser:
        return "Owned by {}".format(DB.WorksharingUtils.GetWorksharingTooltipInfo(doc, el_id).Owner)
    updates = DB.WorksharingUtils.GetModelUpdatesStatus(doc, el_id)
    if updates in (DB.ModelUpdatesStatus.UpdatedInCentral, DB.ModelUpdatesStatus.DeletedInCentral):
        return "Changed in central - Reload Latest first"
    return None


def plan(items):
    """Split into jobs (element id, number text, param) and skips (element id, kind, why).
    Reads only; writes nothing."""
    jobs, skipped = [], []
    notes = {"group": 0, "option": 0, "demolished": 0}
    for el, kind in items:
        src = el.get_Parameter(SOURCE)
        number = src.AsString() if src is not None else None
        dest = el.LookupParameter(LEGACY_NAME)
        if dest is None:
            skipped.append((el.Id, kind, "No '{}' parameter - bind it to {}s".format(LEGACY_NAME, kind)))
        elif dest.StorageType != DB.StorageType.String:
            skipped.append((el.Id, kind, "'{}' is not a text parameter".format(LEGACY_NAME)))
        elif dest.IsReadOnly:
            skipped.append((el.Id, kind, "'{}' is read-only".format(LEGACY_NAME)))
        elif not number:
            skipped.append((el.Id, kind, "Number is empty"))
        elif dest.AsString() == number:
            skipped.append((el.Id, kind, "Already the same"))
        else:
            jobs.append((el.Id, kind, number))
            # Informational counts only, nothing is excluded for these.
            if el.GroupId != INVALID:
                notes["group"] += 1
            option = el.DesignOption
            if option is not None and not option.IsPrimary:
                notes["option"] += 1
            if el.HasPhases() and el.DemolishedPhaseId != INVALID:
                notes["demolished"] += 1
    return jobs, skipped, notes


def borrow(jobs, skipped):
    """Workshared model: drop what others own, then borrow the rest in ONE call before the
    transaction. Returns the jobs that may be written."""
    if not doc.IsWorkshared or not jobs:
        return jobs
    ready = []
    for job in jobs:
        reason = worksharing_reason(job[0])
        if reason:
            skipped.append((job[0], job[1], reason))
        else:
            ready.append(job)
    if ready:
        forms.toast("Borrowing elements from the central model...", title=TOOL_TITLE)
        try:
            got = DB.WorksharingUtils.CheckoutElements(doc, List[DB.ElementId]([j[0] for j in ready]))
        except Exception:
            forms.alert("The central model could not be reached. Nothing was changed.",
                        title=TOOL_TITLE, exitscript=True)
        owned = set(id_value(i) for i in got)
        still = []
        for job in ready:
            if id_value(job[0]) in owned:
                still.append(job)
            else:
                skipped.append((job[0], job[1], "Could not be borrowed - another user took it"))
        ready = still
    return ready


def count_kind(rows, kind):
    return len([r for r in rows if r[1] == kind])


# ---- Plan (read only) -------------------------------------------------------------------------
items = collect()
if not items:
    forms.alert("No rooms or spaces found in this model.", title=TOOL_TITLE, exitscript=True)

link_count = DB.FilteredElementCollector(doc).OfClass(DB.RevitLinkInstance).GetElementCount()
jobs, skipped, notes = plan(items)

if not jobs:
    forms.alert("Nothing to change. {} room(s) and space(s) checked; the reasons are in the "
                "output window.".format(len(items)), title=TOOL_TITLE)
    output.print_md("## {}".format(TOOL_TITLE))
    output.print_table(
        table_data=[[output.linkify(i), k, why] for i, k, why in skipped[:MAX_LISTED]],
        columns=["Element", "Kind", "Why skipped"], title="Nothing was changed")
    script.exit()

# ---- Confirm ----------------------------------------------------------------------------------
question = ("Copy Number into '{}' for {} room(s) and {} space(s) in the whole model?".format(
    LEGACY_NAME, count_kind(jobs, "Room"), count_kind(jobs, "Space")))
if skipped:
    question += "\n\n{} will be skipped (reasons are listed afterwards).".format(len(skipped))
if link_count:
    question += "\n\n{} linked model(s) are not searched.".format(link_count)
if doc.IsWorkshared:
    question += "\n\nThis model is workshared: elements will be borrowed from the central model first."
write_label = "Copy {} Number(s)".format(len(jobs))
if forms.alert(question, title=TOOL_TITLE, options=[write_label, "Cancel"]) != write_label:
    script.exit()

# ---- Borrow (before the transaction) ----------------------------------------------------------
jobs = borrow(jobs, skipped)
if not jobs:
    forms.alert("Nothing to change after the ownership check. The reasons are in the output window.",
                title=TOOL_TITLE)
    output.print_md("## {}".format(TOOL_TITLE))
    output.print_table(
        table_data=[[output.linkify(i), k, why] for i, k, why in skipped[:MAX_LISTED]],
        columns=["Element", "Kind", "Why skipped"], title="Nothing was changed")
    script.exit()

# ---- Write: one transaction, progress with Cancel ----------------------------------------------
changed, refused = [], []
cancelled = False
kept = False
total = len(jobs)

# Own transaction (not "with revit.Transaction"): Cancel must roll everything back, and the
# report must count only what Revit kept.
t = DB.Transaction(doc, "Copy Number to {}".format(LEGACY_NAME))
t.Start()
try:
    with forms.ProgressBar(title="Copying Number ({value} of {max_value})",
                           cancellable=True) as pb:
        for i, (el_id, kind, number) in enumerate(jobs):
            if pb.cancelled:
                cancelled = True
                break
            # Re-fetch by id (never keep Element objects between steps).
            el = doc.GetElement(el_id)
            dest = el.LookupParameter(LEGACY_NAME) if el is not None else None
            if dest is not None and dest.Set(number):     # <- the write
                changed.append((el_id, kind))
            else:
                refused.append((el_id, kind, "Revit refused the value"))
            if i % PROGRESS_STEP == 0:
                pb.update_progress(i + 1, total)
        pb.update_progress(total, total)
    if cancelled:
        t.RollBack()
    else:
        kept = t.Commit() == DB.TransactionStatus.Committed
except Exception:
    if t.HasStarted() and not t.HasEnded():
        t.RollBack()
    # Never the raw exception text.
    forms.alert("Nothing was changed. The copy stopped before it finished. Check that '{}' "
                "is a text parameter bound to Rooms and Spaces, then run again.".format(LEGACY_NAME),
                title=TOOL_TITLE, exitscript=True)

# ---- Report -----------------------------------------------------------------------------------
output.print_md("## {}".format(TOOL_TITLE))
if cancelled:
    output.print_md("**Cancelled. No rooms or spaces were changed.**")
    script.exit()
if not kept:
    output.print_md("**Nothing was changed.** Revit did not keep the change; "
                    "the warning or error it showed explains why.")
    script.exit()

skipped.extend(refused)
output.print_md("**Changed:** {} rooms, {} spaces  |  **Skipped:** {}  |  Scope: whole model".format(
    count_kind(changed, "Room"), count_kind(changed, "Space"), len(skipped)))
if link_count:
    output.print_md("{} linked model(s) were not searched.".format(link_count))
extra = []
if notes["group"]:
    extra.append("{} in groups".format(notes["group"]))
if notes["option"]:
    extra.append("{} in secondary design options".format(notes["option"]))
if notes["demolished"]:
    extra.append("{} demolished".format(notes["demolished"]))
if extra:
    output.print_md("Included in the changed count: " + ", ".join(extra) + ".")
if skipped:
    # Group the reasons first, then list the first rows (5,000 rows would swamp the window).
    reasons = {}
    for _, _, why in skipped:
        key = why.split(" - ")[0] if why.startswith("Owned by") is False else "Owned by another user"
        reasons[key] = reasons.get(key, 0) + 1
    output.print_table(table_data=[[k, v] for k, v in sorted(reasons.items())],
                       columns=["Why skipped", "Count"], title="Skipped, by reason")
    output.print_table(
        table_data=[[output.linkify(i), k, why] for i, k, why in skipped[:MAX_LISTED]],
        columns=["Element", "Kind", "Why skipped"],
        title="Skipped elements (first {} of {})".format(min(MAX_LISTED, len(skipped)), len(skipped)))
output.print_md("One Ctrl+Z undoes this whole change.")

# VERIFY in Revit (on a disposable copy, Revit year of your choice - not run in Revit):
# 1. Bind a text parameter "Legacy No" to Rooms and Spaces. Run the button on the model.
# 2. The confirmation shows room and space counts matching the schedules (same phase).
# 3. After the run, a room schedule with Number and Legacy No shows identical columns.
# 4. Press Ctrl+Z once: every Legacy No is back to its old value.
# 5. Run again: everything is "Already the same", nothing is written.
# 6. Click Cancel in the progress bar mid-run: the report says nothing was changed.
