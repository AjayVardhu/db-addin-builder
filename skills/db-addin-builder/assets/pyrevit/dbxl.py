# -*- coding: utf-8 -*-
"""Read a list from Excel or CSV, by its headings. From db.Addin Builder.

    import dbxl
    rows = dbxl.read_table(path, {"number": ["Sheet Number", "Number"], "name": ["Sheet Name", "Name"]})
    for row in rows:
        row["number"], row["name"]     # always text
        row.line                       # the row in Excel, for messages
        row.problem                    # None, or why this row cannot be trusted

Reads .xlsx, .xlsm, .xls (first worksheet) and .csv. Excel itself is not needed: pyRevit ships xlrd.
Raises ValueError with a sentence for the user when the file or a heading is wrong.
Excel stores 001 in a number cell as 1 and 1-2 as a date. A date is reported in row.problem; for 001,
tell the user to format the column as Text. Hidden and filtered rows are read too.
"""
import os


class Row(dict):
    line = 0
    problem = None


def fold(text):
    return u" ".join(u"{}".format(text).lower().split())


def cell_text(kind, value):
    """(text, problem) of an xlrd cell: 1 text, 2 number, 3 date, 4 true or false, 5 error."""
    if kind == 2 and float(value) == int(value):
        return u"{}".format(int(value)), None
    if kind == 3:
        return u"", "Excel turned this value into a date - format the column as Text"
    if kind == 4:
        return u"TRUE" if value else u"FALSE", None
    if kind == 5:
        return u"", "The cell shows an Excel error"
    return u"{}".format(value).strip(), None


def read_cells(path):
    """Every row as a list of (text, problem)."""
    if os.path.splitext(path)[1].lower() == ".csv":
        import dbcsv
        return [[(u"{}".format(value).strip(), None) for value in row] for row in dbcsv.read_csv(path, keep_empty=True)]
    try:
        import xlrd
    except ImportError:
        raise ValueError("This pyRevit cannot read Excel files. Save the list as CSV UTF-8 and choose that file.")
    try:
        sheet = xlrd.open_workbook(path).sheet_by_index(0)
    except Exception:
        raise ValueError("The file could not be read. Close it in Excel, check that it is a normal Excel "
                         "workbook without a password, and run again.")
    return [[cell_text(cell.ctype, cell.value) for cell in sheet.row(i)] for i in range(sheet.nrows)]


def to_rows(cells, columns):
    """The rows under the headings. columns: {key: [accepted headings]}; case and spaces do not matter."""
    wanted = dict((key, [fold(h) for h in headings]) for key, headings in columns.items())
    for top, row in enumerate(cells[:20]):          # a title above the table is fine
        heads = [fold(text) for text, _problem in row]
        place = dict((key, [heads.index(h) for h in headings if h in heads][:1]) for key, headings in wanted.items())
        if all(place.values()):
            break
    else:
        raise ValueError(u"The first worksheet needs these column headings: {}.".format(
            u", ".join(columns[key][0] for key in sorted(columns))))
    result = []
    for i, row in enumerate(cells[top + 1:]):
        found = Row()
        for key, at in place.items():
            text, problem = row[at[0]] if at[0] < len(row) else (u"", None)
            found[key] = text
            found.problem = found.problem or problem
        found.line = top + i + 2
        if found.problem or any(found.values()):    # empty rows are left out
            result.append(found)
    return result


def read_table(path, columns):
    return to_rows(read_cells(path), columns)
