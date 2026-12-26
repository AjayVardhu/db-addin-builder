# -*- coding: utf-8 -*-
"""Views on a sheet: which can go on it, their real size on paper, what is in the way, rows without
overlaps, and the whole run. From db.Addin Builder.

    import dbsheet
    sheet = dbsheet.open_sheet(TITLE)
    dbsheet.run(TITLE, sheet, dbsheet.candidates(sheet), gap_mm=10)

run asks which views, lets the user drag a box over the free area, measures (placed for a moment, then
rolled back), arranges, places in one Undo step and shows what was left out and why. Parts to use alone:
candidates, title_block, occupied, drawing_area, measure, arrange.

A box is (left, bottom, right, top) in feet of sheet space, y upwards. Your own layout is a function
layout(sizes, area, obstacles, gap): sizes is [(width, height), ...] in order; return one (left, bottom)
or None (no room) for each. arrange and Entry make no Revit call. Engine: IronPython 2.7 (pyRevit default).
"""
import re

EPS = 1e-9


# --- layout (no Revit calls) -------------------------------------------------------------------

def _free_x(width, height, x, top, area, obstacles, gap):
    """The first place at or right of x where the box fits with its top at 'top', or None."""
    bottom = top - height
    if bottom < area[1] - EPS:
        return None
    while x + width <= area[2] + EPS:
        hits = [o for o in obstacles if x < o[2] + gap - EPS and x + width > o[0] - gap + EPS
                and bottom < o[3] + gap - EPS and top > o[1] - gap + EPS]
        if not hits:
            return x
        x = max(o[2] for o in hits) + gap
    return None


def arrange(sizes, area, obstacles, gap):
    """Rows from left to right and top to bottom, tops aligned. A box with no room gives None and the
    smaller ones after it are still tried."""
    result, top, x, row_bottom = [], area[3], area[0], None
    for width, height in sizes:
        left, row_top = _free_x(width, height, x, top, area, obstacles, gap), top
        if left is None:                                    # a lower row, below whatever is in the way
            row_top = top if row_bottom is None else row_bottom - gap
            while row_top - height >= area[1] - EPS:
                left = _free_x(width, height, area[0], row_top, area, obstacles, gap)
                lower = [o[1] - gap for o in obstacles if o[1] - gap < row_top - EPS]
                if left is not None or not lower:
                    break
                row_top = max(lower)
        if left is None:
            result.append(None)
            continue
        same_row = row_bottom is not None and row_top == top
        row_bottom = min(row_bottom, row_top - height) if same_row else row_top - height
        top, x = row_top, left + width + gap
        result.append((left, row_top - height))
    return result


def natural(text):
    """Sort key: 'Level 2' before 'Level 10'."""
    return [(0, int(part), u"") if part.isdigit() else (1, 0, part.lower())
            for part in re.split(r"(\d+)", text) if part]


# --- reading the sheet -------------------------------------------------------------------------

def paper_box(placed, sheet):
    """The box of a viewport (title included) or of anything else drawn on the sheet, or None."""
    from pyrevit import DB
    if not isinstance(placed, DB.Viewport):
        box = placed.get_BoundingBox(sheet)
        return None if box is None else (box.Min.X, box.Min.Y, box.Max.X, box.Max.Y)
    parts = [placed.GetBoxOutline()]
    label = placed.GetLabelOutline()
    if label is not None and not label.IsEmpty:
        parts.append(label)
    return (min(p.MinimumPoint.X for p in parts), min(p.MinimumPoint.Y for p in parts),
            max(p.MaximumPoint.X for p in parts), max(p.MaximumPoint.Y for p in parts))


def title_block(sheet):
    """(title block, its box), or (None, how many there are) when the sheet has none or several."""
    from pyrevit import DB
    blocks = list(DB.FilteredElementCollector(sheet.Document, sheet.Id).OfCategory(
        DB.BuiltInCategory.OST_TitleBlocks).WhereElementIsNotElementType())
    if len(blocks) != 1:
        return None, len(blocks)
    return blocks[0], paper_box(blocks[0], sheet)


def occupied(sheet):
    """The box of everything already drawn on the sheet: viewports, schedules, text, images, imports.
    The title block, its revision schedule and guide grids are not in the list."""
    from pyrevit import DB
    ignore = [DB.ElementId(DB.BuiltInCategory.OST_TitleBlocks), DB.ElementId(DB.BuiltInCategory.OST_GuideGrid)]
    boxes = []
    for element in DB.FilteredElementCollector(sheet.Document, sheet.Id).WhereElementIsNotElementType():
        if element.Category is None or element.Category.Id in ignore or element.OwnerViewId != sheet.Id:
            continue
        if isinstance(element, DB.ScheduleSheetInstance) and element.IsTitleblockRevisionSchedule:
            continue
        box = paper_box(element, sheet)
        if box is not None:
            boxes.append(box)
    return boxes


def issued(sheet):
    """The issued revisions on the sheet, as text."""
    found = [sheet.Document.GetElement(i) for i in sheet.GetAllRevisionIds()]
    return [u"{} {}".format(r.RevisionNumber, r.Description) for r in found if r is not None and r.Issued]


KINDS = {"FloorPlan": "Floor plan", "CeilingPlan": "Ceiling plan", "EngineeringPlan": "Structural plan",
         "AreaPlan": "Area plan", "Elevation": "Elevation", "Section": "Section", "Detail": "Detail",
         "DraftingView": "Drafting view", "Legend": "Legend", "ThreeD": "3D view", "Rendering": "Rendering",
         "Walkthrough": "Walkthrough", "Schedule": "Schedule"}


class Entry(object):
    """One view for the tick list. note: why it cannot be placed, or None."""

    def __init__(self, view, kind, note=None):
        self.view, self.kind, self.note = view, kind, note


def candidates(sheet, kinds=None):
    """Every view and schedule that could go on a sheet, by name, each with the reason when it cannot
    go on this one. kinds: only these, for example ("Section", "Detail")."""
    from pyrevit import DB
    doc, on_sheets, found = sheet.Document, {}, []
    for port in DB.FilteredElementCollector(doc).OfClass(DB.Viewport):
        on_sheets.setdefault(port.ViewId, []).append(port.SheetId)
    for view in DB.FilteredElementCollector(doc).OfClass(DB.View):
        kind = str(view.ViewType)
        if view.IsTemplate or kind not in KINDS or (kinds and kind not in kinds):
            continue
        note = None
        if isinstance(view, DB.ViewSchedule):
            if view.IsTitleblockRevisionSchedule or view.IsInternalKeynoteSchedule:
                continue
        elif not DB.Viewport.CanAddViewToSheet(doc, sheet.Id, view.Id):
            homes = on_sheets.get(view.Id, [])
            note = "Already on this sheet" if sheet.Id in homes else \
                u"Already on {}".format(doc.GetElement(homes[0]).SheetNumber) if homes else "Revit cannot place it here"
        elif isinstance(view, (DB.ViewPlan, DB.ViewSection, DB.View3D)) and not view.CropBoxActive:
            note = "Crop region off - turn on Crop View first"
        found.append(Entry(view, KINDS[kind], note))
    return sorted(found, key=lambda entry: natural(entry.view.Name))


# --- the run -----------------------------------------------------------------------------------

def _stop(title, text):
    from pyrevit import forms
    forms.alert(text, title=title, exitscript=True)


def open_sheet(title):
    """The sheet the user has open. Stops with a message when it is not a sheet."""
    from pyrevit import revit, DB
    sheet = revit.doc.ActiveView
    if not isinstance(sheet, DB.ViewSheet) or sheet.IsPlaceholder:
        _stop(title, "Open the sheet first. If a view on the sheet is activated, double-click outside it.")
    return sheet


def drawing_area(title, sheet):
    """The box the user drags over the free part of the title block, remembered per title block type and
    size. A title block's own outline includes the title strip, so Revit cannot tell where it is free."""
    import dbui
    from Autodesk.Revit.Exceptions import OperationCanceledException
    from pyrevit import revit, UI, forms, script
    block, edge = title_block(sheet)
    if block is None or edge is None:
        _stop(title, "This sheet needs exactly one title block.")
    settings = dbui.Settings(title)
    key = u"{} {:.3f}x{:.3f}".format(sheet.Document.GetElement(block.GetTypeId()).UniqueId, edge[2] - edge[0], edge[3] - edge[1])
    saved, last, new = settings.get(key), "Same area as last time", "Drag a box over the free area"
    choice = forms.CommandSwitchWindow.show(([last] if saved else []) + [new], message="Where may the views go?")
    if choice is None:
        script.exit()
    if choice == last:
        return tuple(edge[i % 2] + saved[i] for i in range(4))
    try:
        with forms.WarningBar(title="Drag a box over the free area of the sheet, without the title strip (Esc to cancel)"):
            box = revit.uidoc.Selection.PickBox(UI.Selection.PickBoxStyle.Enclosing, "Drag a box over the free area")
    except OperationCanceledException:
        script.exit()
    area = (max(min(box.Min.X, box.Max.X), edge[0]), max(min(box.Min.Y, box.Max.Y), edge[1]),
            min(max(box.Min.X, box.Max.X), edge[2]), min(max(box.Min.Y, box.Max.Y), edge[3]))
    if area[2] <= area[0] or area[3] <= area[1]:
        _stop(title, "The box does not cover the title block. Nothing was changed.")
    settings.set(key, [area[i] - edge[i % 2] for i in range(4)])
    return area


def borrow(title, sheet):
    """Workshared model: take the sheet before anything is placed on it, even for measuring."""
    import dbjob
    doc = sheet.Document
    if not doc.IsWorkshared or doc.IsDetached:
        return
    reason = dbjob.locked_reason(sheet, traps=False)
    if reason is None:
        try:
            reason = dbjob.stale_reason(sheet) if dbjob.borrow(doc, [sheet]) else "It could not be borrowed"
        except Exception:
            reason = "The central model could not be reached"
    if reason:
        _stop(title, u"Nothing was changed. The sheet cannot be edited now: {}.".format(reason))


def _create(sheet, view, point):
    from pyrevit import DB
    kind = DB.ScheduleSheetInstance if isinstance(view, DB.ViewSchedule) else DB.Viewport
    return kind.Create(sheet.Document, sheet.Id, view.Id, point)


def measure(sheet, views):
    """Places the views for a moment and rolls that back. Returns one entry per view: (width, height,
    dx, dy), title included, where dx, dy lead from the lower left corner to the point Revit places it
    by; or None when it could not be placed. Call it with no transaction open."""
    from pyrevit import DB
    t = DB.Transaction(sheet.Document, "Measure views")
    t.Start()
    try:
        placed = []
        for view in views:
            try:
                placed.append(_create(sheet, view, DB.XYZ.Zero))
            except Exception:
                placed.append(None)                         # reported by run as "could not be placed"
        sheet.Document.Regenerate()
        sizes = []
        for element in placed:
            box = paper_box(element, sheet) if element is not None else None
            if box is None:
                sizes.append(None)
                continue
            at = element.Point if isinstance(element, DB.ScheduleSheetInstance) else element.GetBoxCenter()
            sizes.append((box[2] - box[0], box[3] - box[1], at.X - box[0], at.Y - box[1]))
        return sizes
    finally:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()


def run(title, sheet, entries, gap_mm=10, layout=arrange):
    """The whole tool. Returns the number of views placed. The order of entries is the order on the sheet."""
    import dbcompat
    import dbpick
    import dbresult
    from pyrevit import revit, DB, forms, script
    doc = sheet.Document
    selected = set(dbcompat.id_value(i) for i in revit.uidoc.Selection.GetElementIds())
    views = dbpick.choose(u"Which views go on sheet {}?".format(sheet.SheetNumber), [
        dbpick.Row(e.view.Name, value=e.view, detail=e.kind, note=e.note,
                   ticked=dbcompat.id_value(e.view.Id) in selected) for e in entries], verb="Place", noun="view")
    if not views:
        return 0
    sent = issued(sheet)
    if sent and forms.alert(u"Sheet {} was already issued:\n{}".format(sheet.SheetNumber, u"\n".join(sent)), title=title,
                            options=["Cancel", "Change the issued sheet"]) != "Change the issued sheet":
        return 0
    area = drawing_area(title, sheet)
    borrow(title, sheet)
    skipped, jobs, kept = [], [], False
    try:
        sizes = []
        for view, size in zip(views, measure(sheet, views)):
            if size is None:
                skipped.append((view, "Revit could not place it - is the view empty?"))
            else:
                sizes.append((view, size))
        gap = DB.UnitUtils.ConvertToInternalUnits(gap_mm, DB.UnitTypeId.Millimeters)
        spots = layout([size[:2] for _view, size in sizes], area, occupied(sheet), gap)
        for (view, size), spot in zip(sizes, spots):
            if spot is not None:
                jobs.append((view, DB.XYZ(spot[0] + size[2], spot[1] + size[3], 0)))
            elif size[0] > area[2] - area[0] or size[1] > area[3] - area[1]:
                skipped.append((view, "Larger than the free area"))
            else:
                skipped.append((view, "No room left"))
        if jobs:
            t = DB.Transaction(doc, title)
            t.Start()
            try:
                for view, point in jobs:
                    _create(sheet, view, point)
                kept = t.Commit() == DB.TransactionStatus.Committed
            finally:
                if t.HasStarted() and not t.HasEnded():
                    t.RollBack()
    except Exception as error:
        script.get_logger().debug(u"{}".format(error))
        _stop(title, "Nothing was changed. The run stopped before it finished, and everything was undone.")
    text = "Nothing was changed. Revit did not keep the change." if jobs and not kept else \
        dbresult.headline(len(jobs), len(skipped), "view", verb="Placed")
    lines = (["One Ctrl+Z removes the views just placed."] if kept else []) + [dbcompat.environment_note()]
    chosen = dbresult.show(title, text, [dbresult.Row(v.Name, reason, value=v.Id) for v, reason in skipped],
                           noun="view", note=u"\n".join(line for line in lines if line))
    if chosen:
        revit.get_selection().set_to(chosen)
    return len(jobs) if kept else 0
