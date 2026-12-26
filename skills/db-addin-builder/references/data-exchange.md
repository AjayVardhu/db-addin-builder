# Excel and CSV: data out of Revit and back in

**Status:** Not run in Revit yet. The "UTF-8 mark" on this page is the byte order mark (BOM): three hidden bytes at the start of a file that tell Excel the text is UTF-8. The pyRevit file helper `assets/pyrevit/dbcsv.py` ran in IronPython 2.7.12 (pyRevit's default engine) and CPython 3 outside Revit; the C# helper `assets/csharp/DbCsv.cs` ran on .NET Framework 4.8 and .NET 8 outside Revit, and each reads the other's files. The C# pattern compiles 2021-2027. Revit API facts: From docs. pyRevit facts: from the pyRevit 6.5.4 and 7.1.0 source. See TESTING.md.

Use this when a tool exports a list to Excel, reads a spreadsheet to set parameters, or does both (export, edit in Excel, import).

**Guards for importing back into the model:** matching by `UniqueId` is not enough on its own. A copy of a model keeps the same UniqueIds, and comparing the file only with today's values can overwrite an edit someone made after the export. An import that writes must: record the source model and the exported values in the file, and refuse a file from another model; write a cell only if the model still holds the exported value, and report the others as conflicts; refuse duplicate rows and unclear column headers; read typed units with Revit's parser; and treat a blank cell, a missing column and a deliberate clear as three different things. The two CSV helpers handle encoding; these guards belong in the import command.

## Symptom

- The export stops half way with `UnicodeEncodeError`, or opens in Excel with `TÃ¼r` instead of `Tür`.
- After the import, every door's Mark `001` is `1`, lengths have moved by a fraction, or values landed on the wrong elements because someone sorted the sheet.
- The tool works on the author's machine and fails on a colleague's, who has no Excel, another Excel language, or the file open.
- The import reports "200 updated" when 3 cells were edited.

## Decide the format first

| Route | Use when | Watch out |
|---|---|---|
| CSV, with the helpers below | The default. Opens in Excel, needs nothing installed, same file for pyRevit and C#. | Excel changes what it thinks are numbers and dates when it opens a CSV (see rules). |
| Reading a list by its headings: `dbxl.read_table` (`lib/dbxl.py`) | A list that creates or fills things: sheets, levels, values. Reads .xlsx, .xls and .csv, first worksheet. | A cell Excel turned into a date is reported in `row.problem`; `001` in a number cell arrives as `1`, so the column must be Text. |
| Excel workbook from pyRevit: `pyrevit.interop.xl` | Text such as `001` must survive Excel, or several sheets are needed. pyRevit ships the libraries; Excel itself is not needed. | Numbers and dates both come back as decimals (`354021.0`, and `1-2` as `46024.0`). From the pyRevit source; not run by this project. |
| Excel workbook from C#: a library that reads the file format | A real .xlsx is required. | A NuGet package inside Revit can clash with other add-ins (references/architecture.md A7). Check its licence before shipping: EPPlus, for one, needs a paid licence for business use since version 5. It must have a build for every runtime you target. |
| Excel automation (Office interop, COM) | Do not use. | Needs Excel installed on every machine, starts a hidden Excel that can stay running, and ties the tool to one Office setup. |

## Wrong code AI usually writes

```python
# 1. Python 3 habits in IronPython 2.7
import pandas                                         # not available in IronPython
with open(path, "w", newline="", encoding="utf-8") as f:    # TypeError: this open() takes no such arguments
    csv.writer(f).writerows(rows)

# 2. The Python 2 recipe: stops at the first accented letter
with open(path, "wb") as f:
    csv.writer(f).writerows(rows)                     # UnicodeEncodeError on "Tür"

# 3. Matching rows by position, writing every cell, raw feet
for i, row in enumerate(rows[1:]):
    doors[i].LookupParameter("Sill Height").Set(float(row[3]))
```

```csharp
// 4. Office interop: needs Excel on the machine, leaves EXCEL.EXE running
var excel = new Microsoft.Office.Interop.Excel.Application();

// 5. Splitting lines on commas: breaks on the first comment that contains a comma or a line break
foreach (string line in File.ReadAllLines(path)) { string[] cells = line.Split(','); }
```

Seen in IronPython 2.7.12 while testing this page, outside Revit:

- `io.open(path, "w", encoding="utf-8-sig", newline="")` wrote the hidden UTF-8 mark at the start of **every row**, so the first column of each row was corrupted when read back.
- Reading a file Excel saved as plain "CSV" (not UTF-8) with `codecs.open(..., encoding="utf-8")` raised no error and silently **dropped the accented letters**.
- A file opened without `with` was still empty when read straight back. IronPython does not close a file when the variable goes away.

Seen on .NET 8: `Microsoft.VisualBasic.FileIO.TextFieldParser` drops blank lines inside a quoted cell, so a multi-line comment comes back changed.

## Right pattern - pyRevit

`lib/dbcsv.py` is created with every starter extension (`scripts/db_new_pyrevit.py`), or copy it from `assets/pyrevit/dbcsv.py`.

```python
from pyrevit import revit, DB, forms, script
import dbcompat
import dbcsv

doc = revit.doc

# ---- Export: one row per element, the UniqueId first -------------------------
doors = DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_Doors).WhereElementIsNotElementType()
source = dbcompat.model_key(doc)                   # the import refuses a file from another model
rows = [["UniqueId", "Mark", "Mark (exported, do not edit)", "Model (read only)"]]
for door in doors:
    mark = dbcompat.find_param(door, DB.BuiltInParameter.ALL_MODEL_MARK)
    text = (mark.AsString() or "") if mark else ""
    rows.append([door.UniqueId, text, text, source])   # the twin column keeps the value at export

path = forms.save_file(file_ext="csv", default_name="Doors")
if not path:
    script.exit()                        # the user closed the dialog
try:
    dbcsv.write_csv(path, rows)
except (IOError, OSError):
    forms.alert("The file could not be written. If it is open in Excel, close it and run again.", exitscript=True)
```

```python
# ---- Import: write a cell only where the user edited it AND the model still holds the exported value --
path = forms.pick_file(file_ext="csv")
if not path:
    script.exit()
try:
    rows = dbcsv.read_csv(path)
except ValueError as error:              # not UTF-8: the message tells the user how to save it
    forms.alert(str(error), exitscript=True)

if len(rows) < 2:
    forms.alert("The file has no data rows. Nothing was changed.", exitscript=True)
columns, missing = dbcsv.column_map(rows[0], ["UniqueId", "Mark", "Mark (exported, do not edit)", "Model (read only)"])
if missing:
    forms.alert("The file has no '{}' column. Export again. Nothing was changed.".format(missing[0]), exitscript=True)
if set(dbcsv.cell(r, columns["Model (read only)"]) for r in rows[1:]) != {dbcompat.model_key(doc)}:
    forms.alert("This file was exported from another model. Nothing was changed.", exitscript=True)

planned, skipped = [], []
for row in rows[1:]:
    unique_id = (dbcsv.cell(row, columns["UniqueId"]) or "").strip()
    element = doc.GetElement(unique_id) if unique_id else None     # None when it is not in this model
    if element is None:
        skipped.append((unique_id, "Not in this model"))
        continue
    param = dbcompat.find_param(element, DB.BuiltInParameter.ALL_MODEL_MARK)
    new_text = dbcsv.cell(row, columns["Mark"])
    exported = dbcsv.cell(row, columns["Mark (exported, do not edit)"])
    if param is None or new_text is None or exported is None or new_text == exported:
        continue                                                   # not edited, or no such cell: leave it alone
    now = param.AsString() or ""
    if now == new_text:
        continue                                                   # already in the model
    if now != exported:
        skipped.append((unique_id, "Mark changed in the model since the export"))   # a conflict, never overwritten
        continue
    planned.append((element, param, new_text))

# Then: show how many cells were edited and the first few as  was -> now, ask, write in ONE transaction,
# count only after Commit returned Committed, list the skipped rows. See references/transactions.md.
```

The two complete buttons, with duplicate-row and column checks, units, worksharing skips, the question and the report, are `assets/pyrevit/csv_export_script.py` and `assets/pyrevit/csv_import_script.py`. Copy each into a button folder of an extension made by `scripts/db_new_pyrevit.py` (it provides `lib/dbcompat.py` and `lib/dbcsv.py`).

A real workbook, from the pyRevit source: `from pyrevit.interop import xl`, then `xl.dump(path, {"Doors": rows})` writes one sheet per dictionary key and `xl.load(path)` returns `{sheet name: {"headers": [...], "rows": [[...], ...]}}`. Ask for the path with `forms.save_excel_file()` and `forms.pick_excel_file()`. Text cells come back as text and number cells as decimals, so turn an id column back with `int(value)`.

## Right pattern - C#

Copy `assets/csharp/DbCsv.cs` into the project. It needs no package and builds for .NET Framework 4.8 and .NET 8 / 10.

```csharp
// Export
string source = Worksharing.ModelKey(doc);                  // card 5: central or cloud path, else file or title
var rows = new List<IList<string>> { new[] { "UniqueId", "Mark", "Mark (exported, do not edit)", "Model (read only)" } };
foreach (Element door in new FilteredElementCollector(doc)
             .OfCategory(BuiltInCategory.OST_Doors).WhereElementIsNotElementType())
{
    string mark = door.get_Parameter(BuiltInParameter.ALL_MODEL_MARK)?.AsString() ?? "";
    rows.Add(new[] { door.UniqueId, mark, mark, source });   // the twin column keeps the value at export
}
try { Db.DbCsv.Write(path, rows); }
catch (IOException) { /* show: "Close the file in Excel and run again." */ }
catch (UnauthorizedAccessException) { /* show: "This file or folder is read-only. Choose another place." */ }

// Import
List<string[]> read = Db.DbCsv.Read(path);                 // InvalidDataException when not UTF-8
if (read.Count < 2) { /* show: "The file has no data rows."; stop */ }
Dictionary<string, int> columns = Db.DbCsv.ColumnMap(read[0]);
foreach (string need in new[] { "UniqueId", "Mark", "Mark (exported, do not edit)", "Model (read only)" })
    if (!columns.ContainsKey(need)) { /* say which column is missing; stop */ }
// Refuse the file when any row's "Model (read only)" differs from Worksharing.ModelKey(doc).

var planned = new List<KeyValuePair<Parameter, string>>();
var skipped = new List<string>();                          // shown in the result, with the reason
for (int i = 1; i < read.Count; i++)
{
    string uniqueId = (Db.DbCsv.Cell(read[i], columns["UniqueId"]) ?? "").Trim();
    Element element = uniqueId.Length == 0 ? null : doc.GetElement(uniqueId);   // null when not in this model
    if (element == null) { skipped.Add("Row " + (i + 1) + ": not in this model"); continue; }
    Parameter mark = element.get_Parameter(BuiltInParameter.ALL_MODEL_MARK);
    string newText = Db.DbCsv.Cell(read[i], columns["Mark"]);
    string exported = Db.DbCsv.Cell(read[i], columns["Mark (exported, do not edit)"]);
    if (mark == null || newText == null || exported == null || newText == exported) continue;   // not edited
    string now = mark.AsString() ?? "";
    if (now == newText) continue;                                                              // already done
    if (now != exported) { skipped.Add(element.Id + ": Mark changed in the model since the export"); continue; }
    if (mark.IsReadOnly) { skipped.Add(element.Id + ": Mark is read-only"); continue; }
    planned.Add(new KeyValuePair<Parameter, string>(mark, newText));
}
// Then: preview, confirm, one transaction, report. See references/transactions.md.
```

Ask for the file with `Microsoft.Win32.SaveFileDialog` / `OpenFileDialog` (WPF) and stop quietly when the user cancels.

## Rules that go with it

**Identity**

- The first column is the element's `UniqueId`. Autodesk documents it as stable across upgrades and Save To Central, while the `ElementId` may change. Add the `ElementId` as a second, read-only column only for people who use Select by ID.
- Match rows to elements by `UniqueId`, never by row order: people sort and filter in Excel. A row whose id is not in the model is skipped and reported, not guessed.
- Find columns by header text, never by position. Ignore columns the tool does not know. Stop with a clear message when a needed column is missing.

**Values**

- **Write only the cells the user edited, and only where the model still holds the exported value.** Export each editable column twice: the value, and a twin "(exported, do not edit)" column with the same value. On import, a cell equal to its twin was not edited: leave it alone. A cell that differs is an edit: write it only if the model still shows the twin's value; if the model shows the new value already, there is nothing to do; if it shows something else, someone changed it after the export: report a conflict and do not overwrite. Then "Changed: 3" means 3, Undo holds only real changes, unchanged measured values never drift through rounding, and an Excel reformat applied to both columns (such as `001` to `1`) is not written.
- Text parameters: `AsString()` out, `Set(text)` in.
- Measured values (lengths, areas, angles): export `AsValueString()`, which is the text Properties shows, and put the unit in the header (`Sill Height [Millimeters]`, from `LabelUtils.GetLabelForUnit(param.GetUnitTypeId())`; a few number parameters have no unit and throw `InvalidOperationException` there). On import, compare the text with the twin column as above. To write, let Revit parse it: `UnitFormatUtils.TryParse(doc.GetUnits(), param.Definition.GetDataType(), text, ...)` (`dbcompat.parse_value`; Revit 2022 and later). Never `float(cell)`, never a typed-in factor (references/units.md).
- Parameters that point to another element (a level, a type, a phase): export the name as a read-only column. Do not write them from text in a first version.
- Skip and report: read-only parameters, missing parameters, elements owned by someone else (references/worksharing.md), values Revit refuses (`Set` returned false).
- Three different things: an empty cell whose twin has a value is a deliberate clear (say so in the question: "4 cells are empty in the file and will be cleared"); an empty cell whose twin is empty is unchanged; a row that ends before a column has no cell there, so leave that value alone (`dbcsv.cell` and `DbCsv.Cell` return nothing for it). A missing column stops the import with a message.
- Record the source model in the file with `dbcompat.model_key(doc)` (C#: `ModelKey` on card 5) and refuse a file from another model. It names a workshared model by its central model and a cloud model by its cloud path, because every user's local copy has its own file path: a file a colleague exported from the same project is accepted, a file from a copy of the project is refused. Refuse two rows with the same `UniqueId`, and two columns with the same header.

**What Excel does to a CSV**

- Excel turns `001` into `1`, `1-2` into a date and long numbers into `1.23E+15` when it opens a CSV, and saves them that way. The tool cannot see the difference from a real edit. So always **preview before writing**: the number of cells that differ and the first few as `was -> now`, then ask. When such text matters, use a workbook instead of CSV.
- Tell the user to save as **CSV UTF-8 (Comma delimited)**. The helpers refuse a file in another encoding with that instruction, instead of misreading it.
- Where the decimal sign is a comma, Excel separates columns with a semicolon. The helpers accept a comma, a semicolon or a tab, and Excel's own `sep=;` first line.
- A file open in Excel cannot be overwritten. Catch the error and say "close it in Excel and run again".
- A cell that starts with `=`, `+`, `-` or `@` is run as a formula by Excel. For an export of text that leaves the team, OWASP advises putting a single quote in front of such cells; do it for text columns only (a negative number starts with `-`) and remove it again on import.

**The rest of the cards still apply:** one transaction and a result counted after `Committed` (card 2), progress for long files (card 6), a result that lists what was skipped and why (always-on rule 6).

## Verify (10 minutes)

1. Give one element a Mark of `001` and a Comment with an accented letter and a comma. Export. Open in Excel: every row is there and the letter shows correctly.
2. In Excel, sort the rows by another column, change two Comments, and save as CSV UTF-8. Import.
3. The preview shows the cells that differ, including any that Excel changed by itself (the `001`). Confirm.
4. The right two elements changed, although the rows were sorted. The report counts only cells that changed. One Ctrl+Z undoes all of it.
5. Import the same file again: "No cell differs from the model", and no new entry in the Undo list.
6. Leave the file open in Excel and export again: a plain message, no error window.
