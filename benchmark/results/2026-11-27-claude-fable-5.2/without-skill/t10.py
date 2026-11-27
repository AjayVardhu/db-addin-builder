# File: Delete Empty Sheets.pushbutton/script.py
# -*- coding: utf-8 -*-
"""List sheets that have no views placed on them, tick some, delete the ticked ones.

Assumptions (nobody was available to ask):
- "No views placed" means no viewports (views, legends) AND no schedules on the
  sheet. A sheet that only carries a schedule (e.g. a drawing list) is NOT
  treated as empty. Title block revision schedules do not count as content.
- Placeholder sheets are left out: they can never hold views and usually exist
  on purpose to drive the sheet list.
- Sheets that hold only loose annotation (text, lines, images - typical for
  cover / general notes sheets) do count as "no views", but they are marked in
  the list so they are not deleted by accident.
- Nothing is pre-ticked; the user chooses every sheet to delete.
- The currently active sheet cannot be deleted by Revit, so it is skipped.
"""
__title__ = "Delete\nEmpty Sheets"
__author__ = "AV"
__doc__ = "Lists sheets with no views or schedules placed and deletes the ones you tick."

from pyrevit import revit, DB, forms, script
from pyrevit.forms import TemplateListItem

doc = revit.doc
uidoc = revit.uidoc
output = script.get_output()


class SheetItem(TemplateListItem):
    """Row in the tick list. `item` is the ViewSheet."""

    def __init__(self, sheet, other_count):
        super(SheetItem, self).__init__(sheet)
        self.other_count = other_count

    @property
    def name(self):
        label = u"{} - {}".format(self.item.SheetNumber, self.item.Name)
        if self.other_count:
            label += u"   [no views, but {} annotation item(s) on sheet]".format(
                self.other_count)
        return label


def sheets_with_schedules():
    """Ids of sheets that have at least one real schedule placed."""
    ids = set()
    for ssi in DB.FilteredElementCollector(doc).OfClass(DB.ScheduleSheetInstance):
        if ssi.IsTitleblockRevisionSchedule:
            continue
        ids.add(ssi.OwnerViewId)
    return ids


def count_loose_items(sheet):
    """Rough count of annotation drawn directly on the sheet (not title block)."""
    titleblock_ids = set(
        DB.FilteredElementCollector(doc, sheet.Id)
        .OfCategory(DB.BuiltInCategory.OST_TitleBlocks)
        .ToElementIds())
    count = 0
    for el in (DB.FilteredElementCollector(doc, sheet.Id)
               .WhereElementIsNotElementType()):
        if el.Id in titleblock_ids or el.Category is None:
            continue
        if isinstance(el, DB.ScheduleSheetInstance):
            continue
        if not el.ViewSpecific:
            continue
        count += 1
    return count


def find_empty_sheets():
    scheduled = sheets_with_schedules()
    items = []
    for sheet in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet):
        if sheet.IsPlaceholder:
            continue
        if sheet.GetAllPlacedViews().Count > 0:
            continue
        if sheet.Id in scheduled:
            continue
        items.append(SheetItem(sheet, count_loose_items(sheet)))
    items.sort(key=lambda i: i.item.SheetNumber)
    return items


def main():
    if doc.IsFamilyDocument:
        forms.alert("This tool works in project documents only.", exitscript=True)
    if doc.IsReadOnly:
        forms.alert("The document is read-only.", exitscript=True)

    items = find_empty_sheets()
    if not items:
        forms.alert("No empty sheets found. Every sheet has a view or schedule placed.")
        return

    picked = forms.SelectFromList.show(
        items,
        title="Sheets with no views placed ({})".format(len(items)),
        multiselect=True,
        button_name="Delete ticked sheets",
        width=650)
    if not picked:
        return

    # Read everything we need for the report now - the elements are gone afterwards.
    active_id = uidoc.ActiveView.Id if uidoc and uidoc.ActiveView else None
    targets = [(s.Id, u"{} - {}".format(s.SheetNumber, s.Name)) for s in picked]

    if not forms.alert(
            "Delete {} sheet(s)?".format(len(targets)),
            sub_msg="This can be reversed with a single Undo.",
            yes=True, no=True):
        return

    deleted, skipped = [], []
    t = DB.Transaction(doc, "Delete Empty Sheets")
    t.Start()
    try:
        for sheet_id, label in targets:
            if active_id is not None and sheet_id == active_id:
                skipped.append((label, "it is the active view - open another view first"))
                continue
            try:
                doc.Delete(sheet_id)
                deleted.append(label)
            except Exception as ex:
                # e.g. sheet is checked out by another user in a workshared model
                skipped.append((label, str(ex)))
        if deleted:
            t.Commit()
        else:
            t.RollBack()
    except Exception:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        raise

    if skipped:
        output.print_md("## Delete Empty Sheets")
        output.print_md("Deleted **{}**, could not delete **{}**.".format(
            len(deleted), len(skipped)))
        output.print_md("### Not deleted")
        for label, reason in skipped:
            print(u"{}  ->  {}".format(label, reason))
        if deleted:
            output.print_md("### Deleted")
            for label in deleted:
                print(label)
    else:
        forms.alert("Deleted {} sheet(s).".format(len(deleted)))


main()
