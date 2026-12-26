# -*- coding: utf-8 -*-
"""lib/dbxl.py reads a real workbook with xlrd 1.1.0 (the version pyRevit ships) in IronPython 2.7.
The published 1.1.0 stops in IronPython on BYTES_IO(b''). pyRevit's copy (4.8.16, 6.5.5 and 7.1.0) has that
one line changed for Python 2, and nothing else that matters here, so the test makes the same change first.
Usage: ipy tests/ipy_excel.py <folder with the xlrd package> <workbook made by tests/make_workbook.py>"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, sys.argv[1])
sys.path.insert(0, os.path.join(HERE, "..", "skills", "db-addin-builder", "assets", "pyrevit"))
source = os.path.join(sys.argv[1], "xlrd", "xlsx.py")
with open(source) as handle:
    text = handle.read()
with open(source, "w") as handle:
    handle.write(text.replace("BYTES_IO(b'')", "BYTES_IO('')"))
import xlrd
import dbxl

assert xlrd.__VERSION__ == "1.1.0", xlrd.__VERSION__
rows = dbxl.read_table(sys.argv[2], {"number": ["Sheet Number"], "name": ["Sheet Name"]})
found = [(r["number"], r["name"], r.line, bool(r.problem)) for r in rows]
wanted = [(u"001", u"T\u00fcr", 4, False), (u"1", u"Roof", 5, False), (u"1.1", u"Plan", 6, False),
          (u"", u"Date", 7, True), (u"A-9", u"", 9, False)]
assert found == wanted, found
try:
    dbxl.read_table(os.path.abspath(__file__) + ".xlsx", {"n": ["N"]})
    raise AssertionError("a missing file was read")
except ValueError as error:
    assert "could not be read" in str(error)
print("Excel list read in " + sys.version.split("\n")[0])
