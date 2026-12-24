# Card 16 - Views and sheets: the size a view takes on paper, and what is already there

**Status:** From docs (Revit API reference 2021, 2024 and 2026, The Building Coder and the Autodesk Revit API forum; each fact names its source below). C#: Compiles 2021-2027. Not yet run in Revit by this project.

## Symptom

- Views placed by the tool overlap each other, the title block or a note already on the sheet.
- The tool measured a view from its crop box and the viewport on the sheet is larger: tags, dimensions and text outside the crop take room too.
- A view with its crop region switched off comes out huge, because the viewport covers every element the view shows.
- A view title runs into the next viewport.
- "Can't add view to sheet": the view is already on another sheet, or it is a dependent view of one that is.
- The layout fits at 1:100 and overflows after the tool changes the scale to 1:50, or the scale change is refused because a view template sets it.
- Schedules are left out, or the tool fails on them: they are not viewports.
- Zones such as "the right-hand strip" land in the wrong place on sheets whose title block is not at the sheet origin.
- The tool rearranged a sheet that was already issued to the client.

## Why

A view has no fixed size on paper until it is placed. Revit decides the viewport outline when it draws the view on the sheet: the crop region, the annotation crop, every tag and dimension, and with the crop region off, every visible element. Annotation keeps its printed size at every scale, so a view drawn at 1:50 is not twice the size of the same view at 1:100. The only reliable size is the one Revit reports for a placed viewport, so a layout tool measures by placing the views for a moment and rolling that back. Schedules are placed as `ScheduleSheetInstance` elements, not viewports, and have their own size question. The sheet itself holds more than viewports: the title block, text, images, imported drawings and schedules all take space.

## The traps

| Trap | How to tell | What to do |
|---|---|---|
| **Outline is not the crop box** | `Viewport.GetBoxOutline()` is "the outline of the viewport on the sheet, excluding the viewport label", in feet of sheet space. It includes annotation within the annotation crop. | Measure with `GetBoxOutline` plus `GetLabelOutline` on a placed viewport. Never compute a size from `View.CropBox` and the scale. |
| **Crop region off** | `view.CropBoxActive` is false on a plan, section, elevation, detail or 3D view. Legends, drafting views and schedules have no crop region, so the test does not apply to them. | The outline covers every element the view shows, which can be the whole building. Report it ("Crop region off", `CropReason`) and leave the view out unless the user turns the crop on. |
| **Annotation keeps paper size** | The tool changes `View.Scale`. | Never scale a measured outline by the scale ratio. Change the scale inside the measuring transaction and measure again. |
| **Scale is fixed** | `view.ViewTemplateId` is set (the template can control the scale); `view.GetPrimaryViewId()` is not `InvalidElementId` (a dependent view shares its primary's scale); `View3D.IsPerspective` (a perspective view has no scale). | Do not change the scale of these views. Report them with the reason. |
| **One view, one sheet** | `Viewport.CanAddViewToSheet(doc, sheetId, viewId)` is false: already placed, a template, or a view type that cannot go on a sheet. Legends are the exception and can be on many sheets. | Ask Revit before each placement and report every view it refused, with the sheet it is already on when there is one. |
| **Schedules are not viewports** | The view is a `ViewSchedule`. `CanAddViewToSheet` does not handle schedules. | Place with `ScheduleSheetInstance.Create(doc, sheetId, scheduleId, point)`. Measure with `instance.get_BoundingBox(sheet)` after a regenerate. A schedule can be on many sheets. |
| **Title block is not at the origin** | The title block's bounding box on the sheet does not start at (0, 0). | Measure zones and margins from the title block instance, not from the sheet origin. A sheet with no title block or with two is reported, not guessed. |
| **The sheet is not empty** | Viewports, schedules, text, images, imported drawings and revision schedules already on the sheet. | Treat each as an obstacle with its outline. The revision schedule inside the title block (`IsTitleblockRevisionSchedule`) is part of the title block. |
| **Placeholder sheets** | `sheet.IsPlaceholder` is true: a line in the sheet list with no drawing behind it. | Leave it out and say so ("Placeholder sheet"). |
| **Workshared models** | `doc.IsWorkshared`. Measuring places views on the sheet for a moment, and that is a change to the sheet. | Borrow the sheets first with `CheckoutElements` and skip the ones another user owns (card 5), then measure. pyRevit's documentation reports that a change which borrows an element on the way clears the Undo history and cannot be rolled back. |
| **Rotated viewports** | `viewport.Rotation` is not `ViewportRotation.None`. | Read the outline after the rotation; it is already on the sheet. `LabelOffset` is measured as if the rotation were None. |
| **The label is separate** | `GetLabelOutline()` (all years); `LabelOffset` and `LabelLineLength` (from Revit 2022) are settable. | Include the label in the outline. To keep labels consistent after moving viewports, set `LabelOffset` and `LabelLineLength`, in sheet feet. |
| **Issued sheets** | `ViewSheet.GetAllRevisionIds()` contains a `Revision` with `Issued` true. | Leave the sheet out by default and name it in the result. Include it only on the user's explicit choice (card 11, "Sheets with issued revisions"). |

## Wrong code AI usually writes

```csharp
// Size from the crop box: no annotation, no label, wrong with the crop off; one Regenerate per view;
// zones from the sheet origin; schedules throw; issued sheets rearranged.
foreach (View view in views)
{
    BoundingBoxXYZ crop = view.CropBox;
    double width = (crop.Max.X - crop.Min.X) / view.Scale;
    Viewport.Create(doc, sheet.Id, view.Id, new XYZ(x + width / 2, 0.5, 0));
    doc.Regenerate();
    x += width + 0.02;
}
```

## Right pattern - C#

Measure first, with nothing kept. Then decide the layout outside Revit (a plain function of sizes, obstacles and the title block outline that can be tested without Revit), and place in one transaction.

```csharp
/// <summary>Size of each view as it would sit on this sheet, label included, in feet of sheet space.
/// Places the views for a moment and rolls the placement back: the model and the Undo list do not change.
/// Call it with no transaction open. Views Revit refuses for this sheet are not in the result.</summary>
public static IDictionary<ElementId, Outline> MeasureOnSheet(Document doc, ViewSheet sheet, IList<ElementId> viewIds)
{
    var sizes = new Dictionary<ElementId, Outline>();
    if (sheet.IsPlaceholder) return sizes;                        // a placeholder sheet holds no views
    var placed = new Dictionary<ElementId, Element>();
    using (var t = new Transaction(doc, "Measure views"))
    {
        t.Start();
        try
        {
            foreach (ElementId viewId in viewIds)
            {
                if (doc.GetElement(viewId) is ViewSchedule)
                    placed[viewId] = ScheduleSheetInstance.Create(doc, sheet.Id, viewId, XYZ.Zero);
                else if (Viewport.CanAddViewToSheet(doc, sheet.Id, viewId))
                    placed[viewId] = Viewport.Create(doc, sheet.Id, viewId, XYZ.Zero);
            }
            doc.Regenerate();                                     // once per sheet, not once per view
            foreach (KeyValuePair<ElementId, Element> pair in placed)
            {
                if (pair.Value == null) continue;                 // nothing was placed, e.g. an empty view
                Outline size = PaperOutline(pair.Value, sheet);
                if (size != null) sizes[pair.Key] = size;
            }
        }
        finally
        {
            if (t.HasStarted() && !t.HasEnded()) t.RollBack();   // measuring only: nothing is kept
        }
    }
    return sizes;
}

/// <summary>Where a viewport or a placed schedule sits on its sheet, label included, in feet of sheet space.</summary>
public static Outline PaperOutline(Element placed, ViewSheet sheet)
{
    Viewport viewport = placed as Viewport;
    if (viewport != null)
    {
        Outline box = viewport.GetBoxOutline();                   // the view and its annotation, no label
        var all = new Outline(box.MinimumPoint, box.MaximumPoint);
        Outline label = viewport.GetLabelOutline();
        if (label != null && !label.IsEmpty)
        {
            all.AddPoint(label.MinimumPoint);
            all.AddPoint(label.MaximumPoint);
        }
        return all;
    }
    BoundingBoxXYZ drawn = placed.get_BoundingBox(sheet);         // schedules, text, images, imports
    return drawn == null ? null : new Outline(drawn.Min, drawn.Max);
}

/// <summary>Everything already on the sheet that new views must not cover. The title block,
/// its revision schedule and guide grids are not in the list.</summary>
public static IList<Outline> Occupied(Document doc, ViewSheet sheet)
{
    var taken = new List<Outline>();
    var titleBlocks = new ElementId(BuiltInCategory.OST_TitleBlocks);
    var guideGrids = new ElementId(BuiltInCategory.OST_GuideGrid);
    foreach (Element element in new FilteredElementCollector(doc, sheet.Id).WhereElementIsNotElementType())
    {
        if (element.Category == null) continue;
        if (element.Category.Id == titleBlocks || element.Category.Id == guideGrids) continue;
        ScheduleSheetInstance schedule = element as ScheduleSheetInstance;
        if (schedule != null && schedule.IsTitleblockRevisionSchedule) continue;
        Outline outline = PaperOutline(element, sheet);
        if (outline != null) taken.Add(outline);
    }
    return taken;
}

/// <summary>The title block's outline on the sheet, or null when the sheet has none or more than one.
/// Zones and margins are measured from this, not from the sheet origin.</summary>
public static Outline TitleBlockOutline(Document doc, ViewSheet sheet)
{
    IList<Element> blocks = new FilteredElementCollector(doc, sheet.Id)
        .OfCategory(BuiltInCategory.OST_TitleBlocks).WhereElementIsNotElementType().ToElements();
    if (blocks.Count != 1) return null;                           // none or several: report the sheet, do not guess
    BoundingBoxXYZ box = blocks[0].get_BoundingBox(sheet);
    return box == null ? null : new Outline(box.Min, box.Max);
}

/// <summary>Why this view must not be placed as it is, or null when its size is under control.
/// Only model views have a crop region: legends, drafting views and schedules are never reported.</summary>
public static string CropReason(View view)
{
    bool canCrop = view is ViewPlan || view is ViewSection || view is View3D;
    return canCrop && !view.CropBoxActive ? "Crop region off" : null;
}

/// <summary>Why the tool must not change this view's scale, or null when it may.</summary>
public static string FixedScaleReason(Document doc, View view)
{
    View3D view3D = view as View3D;
    if (view3D != null && view3D.IsPerspective)
        return "Perspective view: it has no scale";
    if (view.ViewTemplateId != ElementId.InvalidElementId)
        return "Uses view template '" + doc.GetElement(view.ViewTemplateId).Name + "': scale left as it is";
    ElementId primary = view.GetPrimaryViewId();
    if (primary != ElementId.InvalidElementId)
        return "Dependent view: scale follows '" + doc.GetElement(primary).Name + "'";
    return null;
}
```

Place in one transaction named for what the user did ("Place 12 views on A-101"), with `Viewport.Create(doc, sheetId, viewId, boxCenter)` (the point is the centre of the box outline, label excluded) and `ScheduleSheetInstance.Create` for schedules. Check the commit (card 2), and report every view that was not placed, with its reason.

## Right pattern - pyRevit (IronPython 2.7)

```python
from pyrevit import revit, DB

doc = revit.doc


def paper_outline(placed, sheet):
    """Where a viewport or placed schedule sits on its sheet, label included, in sheet feet."""
    if isinstance(placed, DB.Viewport):
        box = placed.GetBoxOutline()
        outline = DB.Outline(box.MinimumPoint, box.MaximumPoint)
        label = placed.GetLabelOutline()
        if label is not None and not label.IsEmpty:
            outline.AddPoint(label.MinimumPoint)
            outline.AddPoint(label.MaximumPoint)
        return outline
    drawn = placed.get_BoundingBox(sheet)
    return None if drawn is None else DB.Outline(drawn.Min, drawn.Max)


def measure_on_sheet(sheet, view_ids):
    """Size of each view on this sheet. Places them for a moment and rolls back."""
    sizes = {}
    if sheet.IsPlaceholder:             # a placeholder sheet holds no views
        return sizes
    t = DB.Transaction(doc, "Measure views")
    t.Start()
    try:
        placed = {}
        for view_id in view_ids:
            if isinstance(doc.GetElement(view_id), DB.ViewSchedule):
                placed[view_id] = DB.ScheduleSheetInstance.Create(doc, sheet.Id, view_id, DB.XYZ.Zero)
            elif DB.Viewport.CanAddViewToSheet(doc, sheet.Id, view_id):
                placed[view_id] = DB.Viewport.Create(doc, sheet.Id, view_id, DB.XYZ.Zero)
        doc.Regenerate()
        for view_id, element in placed.items():
            if element is None:         # nothing was placed, e.g. an empty view
                continue
            outline = paper_outline(element, sheet)
            if outline is not None:
                sizes[view_id] = outline
    finally:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
    return sizes


def crop_reason(view):
    """Why this view must not be placed as it is, or None. Legends, drafting views and schedules
    have no crop region and are never reported."""
    if isinstance(view, (DB.ViewPlan, DB.ViewSection, DB.View3D)) and not view.CropBoxActive:
        return "Crop region off"
    return None


def fixed_scale_reason(view):
    """Why the tool must not change this view's scale, or None when it may."""
    if isinstance(view, DB.View3D) and view.IsPerspective:
        return "Perspective view: it has no scale"
    if view.ViewTemplateId != DB.ElementId.InvalidElementId:
        return "Uses view template '{}': scale left as it is".format(doc.GetElement(view.ViewTemplateId).Name)
    primary = view.GetPrimaryViewId()
    if primary != DB.ElementId.InvalidElementId:
        return "Dependent view: scale follows '{}'".format(doc.GetElement(primary).Name)
    return None
```

The pyRevit versions of `Occupied` and `TitleBlockOutline` follow the C# line by line. Open `DB.Transaction` yourself as above; `with revit.Transaction()` hides a refused commit (card 2).

## Rules

- Measure placed viewports, never crop boxes. Measure every view of one sheet in one rolled-back transaction with one `Regenerate`, outside the command's own transaction. On a workshared model, borrow the sheets before measuring.
- A plan, section, elevation, detail or 3D view whose crop region is off is reported and left out unless the user switches the crop on.
- Never multiply a measured size by a scale ratio. After a scale change, measure again.
- Do not change the scale of a view with a template, a dependent view or a perspective view. Report them.
- Ask `Viewport.CanAddViewToSheet` before each placement. Schedules go through `ScheduleSheetInstance`. Legends and schedules may be on many sheets; other views on one.
- Measure zones and margins from the title block instance. Every element already on the sheet is an obstacle, except the title block, its revision schedule and guide grids.
- Sheet distances are stored in feet like model lengths. Show margins and gaps in the project's units (card 3).
- Sheets with issued revisions are left out by default (card 11).
- Keep the layout calculation outside Revit: it takes sizes, obstacles and the title block outline, and returns positions. Test it without Revit, including a view larger than the sheet, two views of the same size, and a sheet with no free space.
- Pinned viewports stay where they are and count as obstacles (card 11).

## Sources

- `Viewport.GetBoxOutline`: "Returns the outline of the viewport on the sheet, excluding the viewport label", throws `InvalidOperationException` when the viewport is not on a sheet. `GetBoxCenter`, `SetBoxCenter` ("Moves this viewport so that the center of the box outline (excluding the viewport label) is at a given point"), `GetLabelOutline`, `Rotation`, `SheetId` (API reference 2024 and 2026).
- `Viewport.LabelOffset` ("a two-dimensional vector from left bottom corner of the viewport with Rotation set to None to the left end of the viewport label line") and `LabelLineLength` ("measured in feet", "can be negative"): API reference 2026. Not in the 2021 reference; added in Revit 2022 (Revit Ideas, "API for Get / Set viewport title line length & location", marked Implemented in 2022).
- `Viewport.CanAddViewToSheet(Document, ElementId, ElementId)`: schedules are not handled by `Viewport`; use `ScheduleSheetInstance.Create` (API reference 2024). `ScheduleSheetInstance.Create`, `Point`, `ScheduleId`, `Rotation`, `IsTitleblockRevisionSchedule` (API reference 2021 and 2024).
- `Element.get_BoundingBox(View)`: view-specific box, model box when the view box cannot be calculated, null when neither is known (API reference 2024).
- `View.GetPrimaryViewId` ("InvalidElementId if there is no primary view"), `View.ViewTemplateId`, `View.CropBoxActive`, `View.Scale`, `View.Outline` ("The bounds of the view in paper space (in feet)") (API reference 2024).
- `ViewSheet.GetAllRevisionIds`, `Revision.Issued` (API reference 2021 and 2024). `ViewSheet.IsPlaceholder` (API reference 2026).
- `Viewport.Create` returning null when a drafting view was placed: several threads on the Autodesk Revit API forum (From forum).
- Borrowing and the Undo history: pyRevit 7.2.0, `docs/agents/approval.md`, "Workshared models" (From docs, pyRevit).
- That annotation outside the crop box but inside the annotation crop is part of the viewport, and the `Regenerate` call before reading a new viewport's outline: The Building Coder, "Sheet to Model Coordinate Conversion" and "Viewport Positioning and Conceptual Design Automation".

## Verify (10 minutes, on a disposable model)

1. Make a floor plan with a dimension and a tag outside the crop box but inside the annotation crop. Measure it with the tool: the reported size matches the viewport you get by dragging the view onto a sheet by hand, label included. The Undo list has no "Measure views" entry.
2. Switch the crop region off on a second plan: the tool lists it as "Crop region off" and does not place it. A drafting view and a legend in the same run are placed.
3. Give a third view a view template that sets the scale: the tool does not change its scale and names the template.
4. Move the title block away from the sheet origin and add a text note on the sheet. Place views: none covers the title block or the note.
5. Include a schedule and a legend that is already on another sheet: both are placed. Include a plan already on another sheet: it is listed with that sheet's number.
6. Issue a revision that is shown on one sheet: that sheet is listed as issued and left unchanged.
