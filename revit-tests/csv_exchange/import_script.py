# -*- coding: utf-8 -*-
"""Data exchange test, part 2: reads the edited CSV file and writes only the cells that changed."""
# Revit test for references/data-exchange.md. Engine: IronPython 2.7 (pyRevit default).
# Needs lib/dbcompat.py and lib/dbcsv.py. Revit 2022 or later (Definition.GetDataType).

from pyrevit import revit, DB, forms, script

import dbcompat
import dbcsv

TOOL_TITLE = "Doors From CSV"
COLUMNS = [
    ("Mark", DB.BuiltInParameter.ALL_MODEL_MARK),
    ("Comments", DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS),
    ("Sill Height", DB.BuiltInParameter.INSTANCE_SILL_HEIGHT_PARAM),
]

doc = revit.doc
output = script.get_output()
DOORS = DB.ElementId(DB.BuiltInCategory.OST_Doors)


def worksharing_reason(el):
    """Why a workshared element cannot be edited now, or None if it can."""
    if not doc.IsWorkshared:
        return None
    if DB.WorksharingUtils.GetCheckoutStatus(doc, el.Id) == DB.CheckoutStatus.OwnedByOtherUser:
        return "Owned by {}".format(DB.WorksharingUtils.GetWorksharingTooltipInfo(doc, el.Id).Owner)
    updates = DB.WorksharingUtils.GetModelUpdatesStatus(doc, el.Id)
    if updates in (DB.ModelUpdatesStatus.UpdatedInCentral, DB.ModelUpdatesStatus.DeletedInCentral):
        return "Changed in central - Reload Latest first"
    return None


def plan_cell(param, new_text):
    """Compare one cell with the model. Returns (value to set or None, reason it is skipped or None)."""
    if param.StorageType == DB.StorageType.String:
        if new_text == (param.AsString() or ""):
            return None, None                                   # unchanged: leave it alone
        return new_text, None
    if param.StorageType == DB.StorageType.Double:
        if new_text == (param.AsValueString() or ""):
            return None, None                                   # same text as exported: leave it alone
        value = dbcompat.parse_value(doc, param.Definition.GetDataType(), new_text)
        if value is None:
            return None, "'{}' is not a valid value".format(new_text)
        if abs(value - param.AsDouble()) < 1e-9:
            return None, None
        return value, None
    return None, "Only text and measured values are imported by this test"


path = forms.pick_file(file_ext="csv")
if not path:
    script.exit()

try:
    rows = dbcsv.read_csv(path)
except ValueError as error:
    forms.alert(str(error), title=TOOL_TITLE, exitscript=True)
except (IOError, OSError) as error:
    forms.alert("The file could not be read. If it is open in Excel, close it and run again.\n\n{}".format(error),
                title=TOOL_TITLE, exitscript=True)

if len(rows) < 2:
    forms.alert("The file has no data rows.", title=TOOL_TITLE, exitscript=True)

# Columns are found by header text ("Sill Height [Millimeters]" -> "Sill Height"), never by position.
names = [cell.split(" [")[0] for cell in rows[0]]
columns, missing = dbcsv.column_map(names, ["UniqueId"])
if missing:
    forms.alert("The file has no 'UniqueId' column, so rows cannot be matched to doors. Nothing was changed.",
                title=TOOL_TITLE, exitscript=True)
editable_columns, _ = dbcsv.column_map(names, [name for name, key in COLUMNS])

planned, skipped = [], []            # planned: (element, param, value, column, old text, new text)
for row in rows[1:]:
    unique_id = (dbcsv.cell(row, columns["UniqueId"]) or "").strip()
    element = doc.GetElement(unique_id) if unique_id else None
    if element is None:
        skipped.append((None, "Row with UniqueId '{}' is not in this model".format(unique_id)))
        continue
    if not element.Category or element.Category.Id != DOORS:
        skipped.append((element, "Not a door"))
        continue
    reason = worksharing_reason(element)
    if reason:
        skipped.append((element, reason))
        continue
    for name, key in COLUMNS:
        if name not in editable_columns:
            continue
        param = dbcompat.find_param(element, key)
        if param is None:
            continue
        new_text = dbcsv.cell(row, editable_columns[name])
        if new_text is None:
            continue                                            # the row ends before this column: leave it alone
        value, reason = plan_cell(param, new_text)
        if reason:
            skipped.append((element, "{}: {}".format(name, reason)))
        elif value is not None:
            if param.IsReadOnly:
                skipped.append((element, "'{}' is read-only".format(name)))
            else:
                old_text = param.AsString() if param.StorageType == DB.StorageType.String else param.AsValueString()
                planned.append((element, param, value, name, old_text or "", new_text))

output.print_md("## {}".format(TOOL_TITLE))
if not planned:
    output.print_md("**Nothing was changed.** No cell differs from the model.  |  Skipped: {}".format(len(skipped)))
    if skipped:
        output.print_table(
            table_data=[[output.linkify(el.Id) if el else "-", reason] for el, reason in skipped],
            columns=["Element", "Why skipped"], title="Skipped")
    script.exit()

cleared = len([item for item in planned if item[5] == ""])
question = "{} cell(s) differ from the model, in {} door(s).\n\n".format(
    len(planned), len(set(dbcompat.id_value(item[0].Id) for item in planned)))
for element, param, value, name, old_text, new_text in planned[:8]:
    question += "{}:  '{}'  ->  '{}'\n".format(name, old_text, new_text)
if len(planned) > 8:
    question += "... and {} more\n".format(len(planned) - 8)
if cleared:
    question += "\n{} of these cells are empty in the file and will be CLEARED in the model.\n".format(cleared)
question += "\nWrite these changes? One Ctrl+Z will undo them."
if not forms.alert(question, title=TOOL_TITLE, yes=True, no=True):
    script.exit()

changed, refused = [], []
t = DB.Transaction(doc, "Update doors from CSV")
t.Start()
try:
    for element, param, value, name, old_text, new_text in planned:
        if param.Set(value):
            changed.append((element, name, old_text, new_text))
        else:
            refused.append((element, "{}: Revit refused the value '{}'".format(name, new_text)))
    kept = t.Commit() == DB.TransactionStatus.Committed
except Exception as error:
    if t.HasStarted() and not t.HasEnded():
        t.RollBack()
    forms.alert("Nothing was changed. Revit reported:\n\n{}".format(error), title=TOOL_TITLE, exitscript=True)

if not kept:
    output.print_md("**Nothing was changed.** Revit did not keep the change; "
                    "the warning or error it showed explains why.")
    script.exit()

skipped.extend(refused)
output.print_md("**Changed:** {} cell(s)  |  **Skipped:** {}  |  Rows in file: {}".format(
    len(changed), len(skipped), len(rows) - 1))
output.print_table(
    table_data=[[output.linkify(el.Id), name, old, new] for el, name, old, new in changed],
    columns=["Element", "Column", "Was", "Now"], title="Changed cells")
if skipped:
    output.print_table(
        table_data=[[output.linkify(el.Id) if el else "-", reason] for el, reason in skipped],
        columns=["Element", "Why skipped"], title="Skipped")
output.print_md("One Ctrl+Z undoes this whole change.")
