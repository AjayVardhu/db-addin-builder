# -*- coding: utf-8 -*-
# pyRevit script (IronPython 2.7 / CPython 3 compatible):
# Copy the Number of every Room and Space into a text parameter "Legacy No".
#
# Assumptions:
# - "Legacy No" is an instance text parameter already bound to both
#   Rooms (OST_Rooms) and Spaces (OST_MEPSpaces). If it is missing on an
#   element, that element is reported, not created.
# - Unplaced / unenclosed elements (Area == 0) are included, since they still
#   have a Number. Elements with an empty Number are skipped.
# - Elements in worksets owned by other users are skipped and reported.
# - Everything runs in ONE transaction (fast enough for 5,000+ elements,
#   and a single undo step).

from pyrevit import revit, DB, forms, script

doc = revit.doc
output = script.get_output()

TARGET_PARAM = "Legacy No"
CATEGORIES = [DB.BuiltInCategory.OST_Rooms, DB.BuiltInCategory.OST_MEPSpaces]


def collect(bic):
    return (DB.FilteredElementCollector(doc)
            .OfCategory(bic)
            .WhereElementIsNotElementType()
            .ToElements())


def main():
    elements = []
    for bic in CATEGORIES:
        elements.extend(collect(bic))

    if not elements:
        forms.alert("No rooms or spaces found.", exitscript=True)

    updated = 0
    unchanged = 0
    no_param = []
    read_only = []
    empty_number = []
    not_owned = []

    # Checkout status is only relevant for workshared models
    workshared = doc.IsWorkshared

    with revit.Transaction("Copy Number to Legacy No"):
        total = len(elements)
        for i, el in enumerate(elements):
            if i % 250 == 0:
                output.update_progress(i, total)

            # Source: built-in Number parameter (same for Room and Space)
            src = el.get_Parameter(DB.BuiltInParameter.ROOM_NUMBER)
            number = src.AsString() if src else None
            if not number:
                empty_number.append(el.Id)
                continue

            # Target: look up by name (instance parameter)
            target = el.LookupParameter(TARGET_PARAM)
            if target is None or target.StorageType != DB.StorageType.String:
                no_param.append(el.Id)
                continue
            if target.IsReadOnly:
                read_only.append(el.Id)
                continue

            if target.AsString() == number:
                unchanged += 1
                continue

            # Skip elements checked out by someone else
            if workshared:
                status = DB.WorksharingUtils.GetCheckoutStatus(doc, el.Id)
                if status == DB.CheckoutStatus.OwnedByOtherUser:
                    not_owned.append(el.Id)
                    continue

            target.Set(number)
            updated += 1

        output.update_progress(total, total)

    # Report
    output.print_md("## Copy Number to '{}'".format(TARGET_PARAM))
    output.print_md("- Rooms/Spaces processed: **{}**".format(len(elements)))
    output.print_md("- Updated: **{}**".format(updated))
    output.print_md("- Already up to date: **{}**".format(unchanged))
    output.print_md("- Empty Number (skipped): **{}**".format(len(empty_number)))
    output.print_md("- Missing/non-text '{}' parameter: **{}**".format(
        TARGET_PARAM, len(no_param)))
    output.print_md("- Read-only parameter: **{}**".format(len(read_only)))
    output.print_md("- Owned by another user: **{}**".format(len(not_owned)))

    for title, ids in (("Missing parameter", no_param),
                       ("Read-only", read_only),
                       ("Owned by other user", not_owned),
                       ("Empty number", empty_number)):
        if ids:
            output.print_md("### " + title)
            for eid in ids[:100]:
                print(output.linkify(eid))
            if len(ids) > 100:
                print("... and {} more".format(len(ids) - 100))


main()
