# -*- coding: utf-8 -*-
"""Doors from CSV: reads the file csv_export_script.py wrote and writes only the cells the user edited."""
# Starter for references/data-exchange.md. Engine: IronPython 2.7 (pyRevit default).
# Needs lib/dbcompat.py and lib/dbcsv.py. Revit 2022 or later (Definition.GetDataType).
#
# The guard: each edited column has an "(exported, do not edit)" twin holding the value at export.
#   cell == exported value            -> the user did not edit it: leave the model alone
#   model now == cell                 -> already done: leave it alone
#   model now == exported value       -> write the cell
#   anything else                     -> someone changed the model after the export: report a conflict
# A row that ends before a column leaves that value alone; an empty cell where the export had a value
# is a deliberate clear, counted separately in the question.

from pyrevit import revit, DB, forms, script

import dbcompat
import dbcsv

TOOL_TITLE = "Doors From CSV"
COLUMNS = [
    ("Mark", DB.BuiltInParameter.ALL_MODEL_MARK),
    ("Comments", DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS),
    ("Sill Height", DB.BuiltInParameter.INSTANCE_SILL_HEIGHT_PARAM),
]
EXPORTED = " (exported, do not edit)"

doc = revit.doc
output = script.get_output()
DOORS = DB.ElementId(DB.BuiltInCategory.OST_Doors)


def model_name(document):
    return document.PathName or document.Title


def stop(message):
    forms.alert(message + " Nothing was changed.", title=TOOL_TITLE, exitscript=True)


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


def model_text(param):
    if param.StorageType == DB.StorageType.String:
        return param.AsString() or ""
    return param.AsValueString() or ""


def plan_cell(param, new_text, exported_text):
    """Returns (value to set or None, reason it is skipped or None)."""
    if new_text == exported_text:
        return None, None                                       # not edited
    now = model_text(param)
    if now == new_text:
        return None, None                                       # already in the model
    if now != exported_text:
        return None, "changed in the model since the export (now '{}'); export again".format(now)
    if param.IsReadOnly:
        return None, "read-only"
    if param.StorageType == DB.StorageType.String:
        return new_text, None
    if param.StorageType == DB.StorageType.Double:
        if not new_text.strip():
            return None, "an empty measured value is not imported"
        value = dbcompat.parse_value(doc, param.Definition.GetDataType(), new_text)
        if value is None:
            return None, "'{}' is not a valid value".format(new_text)
        return value, None
    return None, "only text and measured values are imported"


path = forms.pick_file(file_ext="csv")
if not path:
    script.exit()

try:
    rows = dbcsv.read_csv(path)
except ValueError as error:                 # not UTF-8: dbcsv's message tells the user how to save it
    forms.alert(str(error), title=TOOL_TITLE, exitscript=True)
except (IOError, OSError):
    stop("The file could not be read. If it is open in Excel, close it and run again.")

if len(rows) < 2:
    stop("The file has no data rows.")

# Columns are found by header text ("Sill Height [Millimeters]" -> "Sill Height"), never by position.
names = [cell.split(" [")[0].strip() for cell in rows[0]]
if len(set(names)) != len(names):
    stop("Two columns in the file have the same name, so it is unclear which one to read.")
columns, missing = dbcsv.column_map(names, ["UniqueId", "Model (read only)"])
if missing:
    stop("The file has no '{}' column. Export the doors again and edit that file.".format(missing[0]))
editable, _ = dbcsv.column_map(names, [name for name, key in COLUMNS])
baseline, _ = dbcsv.column_map(names, [name + EXPORTED for name, key in COLUMNS])
for name in editable:
    if name + EXPORTED not in baseline:
        stop("The column '{}' has no '{}' column beside it. Export the doors again and edit that file."
             .format(name, name + EXPORTED))

sources = set((dbcsv.cell(row, columns["Model (read only)"]) or "").strip() for row in rows[1:])
if sources != {model_name(doc)}:
    stop("This file was exported from another model ({}). Open that model, or export from this one."
         .format(", ".join(sorted(s for s in sources if s)) or "unknown"))

seen = set()
for row in rows[1:]:
    unique_id = (dbcsv.cell(row, columns["UniqueId"]) or "").strip()
    if unique_id and unique_id in seen:
        stop("The same door appears in two rows (UniqueId {}). Remove one row and run again.".format(unique_id))
    seen.add(unique_id)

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
        if name not in editable:
            continue
        param = dbcompat.find_param(element, key)
        new_text = dbcsv.cell(row, editable[name])
        exported_text = dbcsv.cell(row, baseline[name + EXPORTED])
        if param is None or new_text is None or exported_text is None:
            continue                                            # no such parameter or cell: leave it alone
        value, reason = plan_cell(param, new_text, exported_text)
        if reason:
            skipped.append((element, "{}: {}".format(name, reason)))
        elif value is not None:
            planned.append((element, param, value, name, model_text(param), new_text))

output.print_md("## {}".format(TOOL_TITLE))
if not planned:
    output.print_md("**Nothing was changed.** No edited cell needs writing.  |  Skipped: {}".format(len(skipped)))
    if skipped:
        output.print_table(
            table_data=[[output.linkify(el.Id) if el else "-", reason] for el, reason in skipped],
            columns=["Element", "Why skipped"], title="Skipped")
    script.exit()

cleared = len([item for item in planned if item[5] == ""])
question = "{} cell(s) were edited in the file, in {} door(s).\n\n".format(
    len(planned), len(set(dbcompat.id_value(item[0].Id) for item in planned)))
for element, param, value, name, old_text, new_text in planned[:8]:
    question += "{}:  '{}'  ->  '{}'\n".format(name, old_text, new_text)
if len(planned) > 8:
    question += "... and {} more\n".format(len(planned) - 8)
if cleared:
    question += "\n{} of these cells are empty in the file and will be CLEARED in the model.\n".format(cleared)
if skipped:
    question += "\n{} row(s) or cell(s) will be skipped; the report lists why.\n".format(len(skipped))
question += "\nOne Ctrl+Z will undo the whole import."
write_label = "Write {} change(s)".format(len(planned))
if forms.alert(question, title=TOOL_TITLE, options=[write_label, "Cancel"]) != write_label:
    script.exit()

changed, refused = [], []
kept = False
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
    output.print_md("Details for support: `{}`".format(type(error).__name__))
    stop("Revit stopped the import before it finished.")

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
