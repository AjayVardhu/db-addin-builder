# -*- coding: utf-8 -*-
"""CSV files that Excel and a Revit tool can both read. From db.Addin Builder.

Put this file in the extension's lib/ folder and use it from any button:

    import dbcsv
    dbcsv.write_csv(path, rows)        # rows: a list of lists; first row is the header
    rows = dbcsv.read_csv(path)        # a list of lists of text

Why not the csv module directly: in pyRevit's default engine (IronPython 2.7) the usual
recipes either stop on the first accented letter, write a hidden mark at the start of every
row, or read a file saved in the wrong encoding without any error and drop letters from it.
These two functions avoid all three. Engine: IronPython 2.7 (pyRevit default) and CPython 3.
"""
import codecs
import csv
import re

try:                                     # .NET is present in pyRevit (both engines) and Dynamo
    from System.IO import File
    from System.Text import UTF8Encoding
except ImportError:                      # plain Python, for tests outside Revit
    File = None

BOM = u"\ufeff"                          # written as an escape: the character itself is invisible
NOT_UTF8 = ("This file is not saved as UTF-8, so its text cannot be read safely. "
            "In Excel choose File > Save As and the type 'CSV UTF-8 (Comma delimited)', then try again.")


def write_csv(path, rows):
    """Write rows to a UTF-8 CSV file with the mark Excel needs to show every language correctly.

    Give text and whole numbers as they are. Format measured values (lengths, areas) as text
    yourself before calling this, so the file holds what the user should see.
    Raises IOError if the file is open in Excel: catch it and ask the user to close the file.
    """
    with codecs.open(path, "w", encoding="utf-8-sig") as handle:
        csv.writer(handle, lineterminator="\r\n").writerows(rows)


def _read_text(path):
    """The whole file as text. Raises ValueError when the bytes are not UTF-8."""
    if File is not None:
        data = File.ReadAllBytes(path)
        try:
            return UTF8Encoding(False, True).GetString(data)     # True: refuse bytes that are not UTF-8
        except Exception:
            raise ValueError(NOT_UTF8)
    with open(path, "rb") as handle:
        data = handle.read()
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError(NOT_UTF8)


def read_csv(path, keep_empty=False):
    """Read a CSV file saved by write_csv or by Excel ('CSV UTF-8'). Returns a list of rows of text.

    Accepts a comma, a semicolon or a tab between columns: Excel uses a semicolon where the
    decimal sign is a comma. Rows that are completely empty are left out,
    unless keep_empty is True (then the position in the list is the row number in Excel).
    Raises ValueError with a message for the user when the file is not UTF-8.
    """
    text = _read_text(path)
    if text.startswith(BOM):
        text = text[1:]
    if u"\n" not in text:
        text = text.replace(u"\r", u"\n")                   # old Mac line ends
    first_line = text.split(u"\n", 1)[0].strip()
    if first_line.lower().startswith(u"sep=") and len(first_line) == 5:
        delimiter = first_line[4]                           # Excel's own "sep=;" first line
        text = text.split(u"\n", 1)[1] if u"\n" in text else u""
    else:
        outside_quotes = re.sub(u'"[^"]*"', u"", first_line)
        delimiter = max(u",;\t", key=outside_quotes.count)
    lines = re.findall(u"[^\n]*\n|[^\n]+", text)             # keep line ends: cells may hold line breaks
    rows = list(csv.reader(lines, delimiter=str(delimiter)))
    return [row for row in rows if keep_empty or any(cell.strip() for cell in row)]


def cell(row, index):
    """The text of one cell, or None when the row ends before that column.

    None means "this row has no such cell": leave the model value alone. An empty text ""
    means the cell is there and empty: the user cleared it."""
    return row[index] if index < len(row) else None


def column_map(header, required):
    """Find columns by header text, whatever order Excel left them in.

    Returns ({name: index}, [names that are missing]). Never rely on column positions.
    """
    found, missing = {}, []
    cleaned = [cell.strip() for cell in header]
    for name in required:
        if name in cleaned:
            found[name] = cleaned.index(name)
        else:
            missing.append(name)
    return found, missing
