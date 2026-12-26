# -*- coding: utf-8 -*-
"""__TOOLTIP__"""
# db.Addin Builder starter for views on a sheet. Engine: IronPython 2.7 (pyRevit default). lib/dbsheet.py does
# the tick list, the free area, the real size of each view on paper, the placing and the result.
import dbsheet

TITLE = "__TITLE__"

sheet = dbsheet.open_sheet(TITLE)
# Order on the sheet: by name. For another order, sort this list, for example:
#   entries.sort(key=lambda e: (e.kind, dbsheet.natural(e.view.Name)))
# Only some kinds: dbsheet.candidates(sheet, kinds=("Section", "Detail"))
entries = dbsheet.candidates(sheet)

# Rows, left to right and top to bottom. For another layout (columns, a grid, centred) pass
# layout=my_layout: a function (sizes, area, obstacles, gap) that returns one (left, bottom) or None each.
dbsheet.run(TITLE, sheet, entries, gap_mm=10)
