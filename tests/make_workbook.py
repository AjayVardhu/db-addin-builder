"""A small real workbook for tests/ipy_excel.py: text 001, numbers, a date, an empty row. Needs openpyxl."""
import datetime
import sys

import openpyxl

book = openpyxl.Workbook()
for row in (["Drawing list"], [], ["Sheet Number", " sheet  name"], ["001", "T\u00fcr"], [1, "Roof"], [1.10, "Plan"],
            [datetime.datetime(2026, 1, 2), "Date"], [], ["A-9", None]):
    book.active.append(row)
book.save(sys.argv[1])
