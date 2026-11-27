# file: CopyNumberToLegacyNo.pushbutton/script.py
# -*- coding: utf-8 -*-
"""Copy the Number of every Room and Space into the text parameter "Legacy No"."""

# Assumptions (nobody was available to ask):
# - "Legacy No" already exists as an instance TEXT parameter bound to Rooms and
#   Spaces. The script does not create it; it stops with a message if no room
#   or space carries it.
# - "All" includes unplaced / not enclosed / redundant rooms and spaces, in
#   every phase and design option, because they still carry a Number.
# - Existing "Legacy No" values are overwritten; elements whose value already
#   matches are left untouched (keeps the sync small on workshared models).
# - Everything goes into ONE transaction, so the run is a single undo step.
# - Rooms/spaces inside model groups: if "Legacy No" is not set to "Values can
#   vary by group instance", Revit may refuse the write; those are reported.

__title__ = "Number ->\nLegacy No"
__doc__ = 'Copies Number into "Legacy No" for all Rooms and Spaces.'

from System.Collections.Generic import List

from pyrevit import DB, forms, revit, script

TARGET_PARAM = "Legacy No"
MAX_LISTED = 50  # cap on-screen lists so the output window stays responsive

doc = revit.doc
output = script.get_output()
logger = script.get_logger()


def get_target_param(elem):
    """Return the text parameter named TARGET_PARAM, or None.

    GetParameters is used instead of LookupParameter because several
    parameters can share a name; we want the one that stores text.
    """
    for p in elem.GetParameters(TARGET_PARAM):
        if p.StorageType == DB.StorageType.String:
            return p
    return None


def editable_by_me(elem_id):
    """False if another user owns the element or it is out of date vs central."""
    if not doc.IsWorkshared:
        return True
    wu = DB.WorksharingUtils
    if wu.GetCheckoutStatus(doc, elem_id) == DB.CheckoutStatus.OwnedByOtherUser:
        return False
    status = wu.GetModelUpdatesStatus(doc, elem_id)
    if status in (DB.ModelUpdatesStatus.UpdatedInCentral,
                  DB.ModelUpdatesStatus.DeletedInCentral):
        return False
    return True


def list_elements(title, ids):
    if not ids:
        return
    output.print_md("**{} ({})**".format(title, len(ids)))
    for eid in ids[:MAX_LISTED]:
        print(output.linkify(eid))
    if len(ids) > MAX_LISTED:
        print("... and {} more".format(len(ids) - MAX_LISTED))


def main():
    if doc.IsFamilyDocument:
        forms.alert("Run this in a project, not a family.", exitscript=True)
    if doc.IsReadOnly:
        forms.alert("The document is read-only.", exitscript=True)

    cats = List[DB.BuiltInCategory]()
    cats.Add(DB.BuiltInCategory.OST_Rooms)
    cats.Add(DB.BuiltInCategory.OST_MEPSpaces)
    elements = (DB.FilteredElementCollector(doc)
                .WherePasses(DB.ElementMulticategoryFilter(cats))
                .WhereElementIsNotElementType()
                .ToElements())
    # The category filter can also return non-spatial elements in rare cases
    # (e.g. room separation helpers); keep only real rooms/spaces.
    elements = [e for e in elements if isinstance(e, DB.SpatialElement)]

    if not elements:
        forms.alert("No rooms or spaces found in this model.", exitscript=True)

    # ---- Pass 1 (read-only): decide what needs writing ----------------------
    to_write = []        # (element id, parameter, new value)
    missing_param = []   # parameter not bound to this element's category
    read_only = []       # parameter exists but cannot be written
    not_editable = []    # owned by another user / out of date
    unchanged = 0

    for elem in elements:
        param = get_target_param(elem)
        if param is None:
            missing_param.append(elem.Id)
            continue

        number = elem.Number or ""
        if (param.AsString() or "") == number:
            unchanged += 1
            continue

        if param.IsReadOnly:
            read_only.append(elem.Id)
            continue
        if not editable_by_me(elem.Id):
            not_editable.append(elem.Id)
            continue

        to_write.append((elem.Id, param, number))

    if len(missing_param) == len(elements):
        forms.alert(
            'No room or space has a text parameter named "{}".\n\n'
            "Add it as an instance Text parameter bound to Rooms and Spaces "
            "(Manage > Project Parameters), then run again.".format(TARGET_PARAM),
            exitscript=True)

    # ---- Pass 2: one transaction for all writes -----------------------------
    failed = []
    written = 0
    if to_write:
        t = DB.Transaction(doc, 'Copy Number to "{}"'.format(TARGET_PARAM))
        t.Start()
        try:
            for elem_id, param, number in to_write:
                try:
                    if param.Set(number):
                        written += 1
                    else:
                        failed.append(elem_id)
                except Exception as err:
                    logger.debug("Element %s: %s", elem_id, err)
                    failed.append(elem_id)
            if t.Commit() != DB.TransactionStatus.Committed:
                written = 0
                forms.alert("Revit did not commit the changes; nothing was "
                            "written.", exitscript=True)
        except Exception:
            if t.HasStarted() and not t.HasEnded():
                t.RollBack()
            raise

    # ---- Report -------------------------------------------------------------
    output.print_md('## Number -> "{}"'.format(TARGET_PARAM))
    print("Rooms and spaces found : {}".format(len(elements)))
    print("Updated                : {}".format(written))
    print("Already up to date     : {}".format(unchanged))
    skipped = (len(missing_param) + len(read_only)
               + len(not_editable) + len(failed))
    print("Not updated            : {}".format(skipped))

    list_elements('Parameter "{}" not present'.format(TARGET_PARAM),
                  missing_param)
    list_elements("Parameter is read-only", read_only)
    list_elements("Owned by another user or out of date (sync/reload first)",
                  not_editable)
    list_elements("Revit refused the value (e.g. grouped element)", failed)


if __name__ == "__main__":
    main()
