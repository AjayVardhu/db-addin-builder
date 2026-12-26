#!/usr/bin/env python3
# db-check: skip-file -- a Python 3 tool of this skill, not Revit code
"""Create a pyRevit button that already follows the db.Addin Builder rule cards.

Copies tested starter files instead of writing them from scratch. Standard library only.

  python db_new_pyrevit.py --out <folder> --button "Door Audit" --kind read
  python db_new_pyrevit.py --out <folder> --button "Mark Checked" --kind write \
      --extension MyTools --tab MyTools --panel QA --author "Your Name"

Many items, one new value each (inputs, preview, progress, one Undo step and result are ready):
--kind rename  find and replace plus prefix, on the views the user ticks
--kind number  the next free numbers, on doors without a Mark
--kind sheets  create sheets from an Excel or CSV list
--kind set     one value for a parameter of the chosen elements
Other complete tools:
--kind place   places views on the open sheet in rows, without overlaps
--kind report  a read-only report with several checks
--kind read    a read-only list for one check
--kind write   a fixed change to one parameter
--kind window  a tool with your own dialog (ui.xaml)
For the first six the new script is printed, ready to edit.

Creates <out>/<Extension>.extension/<Tab>.tab/<Panel>.panel/<Button>.pushbutton/
with script.py, bundle.yaml, icon.png, icon.dark.png (and ui.xaml for --kind window), and
the shared helpers in lib/ at the extension root: dbcompat, dbui, dbcsv, dbtheme, dbpick, dbprogress,
dbresult, dbjob, dbreport, dbsheet and dbxl (.py, with a .xaml for each one that draws).
An existing button folder is never overwritten.
"""
import argparse
import re
import struct
import sys
import zlib
from pathlib import Path

JOBS = ("rename", "number", "sheets", "set", "place", "report")
TOOLTIPS = {
    "rename": "Finds and replaces text in the names of the views you tick, with an optional prefix.",
    "number": "Gives every door without a Mark the next free number.",
    "sheets": "Creates sheets from an Excel or CSV list with the title block you choose.",
    "place": "Places the views you choose on the open sheet, in rows without overlaps.",
    "report": "Checks the model and lists what it finds. Reads only; the model is not changed."}
COMMON = ("It skips, with a reason: elements in groups, secondary design options, demolished or nested ones, and "
          "elements a colleague owns or has changed in central. One Ctrl+Z undoes the run. The inputs remember "
          "the last values.")
TELL = {            # what the user should hear about the tool, and the check to run in Revit
    "rename": [COMMON, "Views selected in Revit start ticked. A prefix is not added twice. A name that is taken or has a "
               "character Revit forbids ({3D} has two) is skipped. Sheets and templates are not listed.",
               "Check: tick two views, add the prefix TEST_, run, then one Ctrl+Z brings both names back."],
    "number": [COMMON, "With nothing selected it asks: pick, active view or whole model. Numbers continue after the highest one "
               "in the whole model; gaps are filled only when the box is ticked, because a gap can be a deleted door on an "
               "issued drawing. Linked models are not numbered.",
               "Workshared: Reload Latest before and Synchronize after, because a number a colleague has not "
               "synchronized cannot be seen. One person numbers at a time.",
               "Check: empty two Marks, run, the result says 2, then one Ctrl+Z empties them again."],
    "sheets": ["First worksheet, headings Sheet Number and Sheet Name (Number and Name work too); .xlsx, .xlsm, .xls "
               "or .csv; Excel is not needed. Format the number column as Text: Excel stores 001 as 1 and 1.10 as 1.1. "
               "Hidden rows are read too. Sheets that exist are never changed. One Ctrl+Z removes the new sheets.",
               "Check: a list with one new number, one that exists and one without a name gives 1 sheet and 2 skipped."],
    "set": [COMMON, "With nothing selected it asks: pick or active view (whole model only when the tool has one category). An empty "
            "box changes nothing; to empty the parameter, tick the box for it.",
            "Check: run it on two elements, the result says 2, then one Ctrl+Z brings the old values back."],
    "place": ["Open the sheet first. The user ticks the views, then drags a box over the free part of the sheet, without "
              "the title strip; the box is cut at the title block's edge and remembered for that title block. Views keep their scale, titles count "
              "in the size, and what is on the sheet stays and is avoided.",
              "Not placed, with the reason: views on another sheet, views with Crop View off, and views with no room. "
              "Legends and schedules can be on many sheets. A sheet with issued revisions asks first. One Ctrl+Z.",
              "Check: on a test sheet with a text note, place a plan, a legend and a schedule. Nothing overlaps or "
              "leaves the box."],
    "report": ["It only reads. Linked models are not checked, closed worksets can hide elements, a link selects at most 50 "
               "elements and a table shows 500 rows. A view that is not on a sheet is not always unused.",
               "Check: compare the number of warnings with Manage > Review Warnings, and click one link in each table."]}
ASSETS = Path(__file__).resolve().parents[1] / "assets" / "pyrevit"


def safe(name):
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", name).strip().rstrip(".")
    if not cleaned:
        raise SystemExit("Name is empty after removing characters Windows does not allow: %r" % name)
    return cleaned


def icon_png(rgb, size=64):
    """A simple ring icon as PNG bytes. Replace with your own artwork when ready."""
    centre, outer, inner = (size - 1) / 2.0, size * 0.44, size * 0.27
    rows = bytearray()
    for y in range(size):
        rows.append(0)
        for x in range(size):
            distance = ((x - centre) ** 2 + (y - centre) ** 2) ** 0.5
            alpha = 255 if inner <= distance <= outer else 0
            rows.extend(rgb + (alpha,))

    def chunk(kind, data):
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(bytes(rows), 9)) + chunk(b"IEND", b"")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Create a pyRevit button from db.Addin Builder starters.")
    parser.add_argument("--out", required=True, help="folder that will hold the .extension folder")
    parser.add_argument("--button", required=True, help='button name, for example "Door Audit"')
    parser.add_argument("--kind", choices=JOBS + ("read", "write", "window"), default="read")
    parser.add_argument("--extension", default="MyTools")
    parser.add_argument("--tab", default=None, help="ribbon tab name (default: the extension name)")
    parser.add_argument("--panel", default="Tools")
    parser.add_argument("--author", default="")
    parser.add_argument("--tooltip", default=None)
    args = parser.parse_args(argv)

    button = safe(args.button)
    extension = safe(args.extension)
    tab = safe(args.tab or args.extension)
    panel = safe(args.panel)
    tooltip = args.tooltip or TOOLTIPS.get(args.kind) or (
        "Lists elements with an empty parameter. Reads only; the model is not changed." if args.kind == "read"
        else "Sets a text parameter on the selected elements. One undo step. Reports what was skipped."
        if args.kind in ("write", "set")
        else "Opens a dialog to set a text parameter on the selected elements, with a preview. One undo step.")

    ext_dir = Path(args.out) / (extension + ".extension")
    button_dir = ext_dir / (tab + ".tab") / (panel + ".panel") / (button + ".pushbutton")
    if button_dir.exists():
        raise SystemExit("Already exists, nothing was changed: %s" % button_dir)
    button_dir.mkdir(parents=True)

    def quoted(text):
        return text.replace("\\", "\\\\").replace('"', '\\"')

    source = "job_%s.py" % args.kind if args.kind in JOBS else args.kind + "_script.py"
    template = (ASSETS / source).read_text(encoding="utf-8")
    script_text = template.replace("__TITLE__", quoted(button)).replace("__TOOLTIP__", quoted(tooltip))
    (button_dir / "script.py").write_text(script_text, encoding="utf-8")

    if args.kind == "window":
        (button_dir / "ui.xaml").write_text((ASSETS / "window.xaml").read_text(encoding="utf-8"), encoding="utf-8")

    bundle = 'title: "%s"\ntooltip: "%s"\n' % (quoted(button), quoted(tooltip))
    if args.author:
        bundle += 'author: "%s"\n' % quoted(args.author)
    (button_dir / "bundle.yaml").write_text(bundle, encoding="utf-8")

    (button_dir / "icon.png").write_bytes(icon_png((40, 40, 40)))
    (button_dir / "icon.dark.png").write_bytes(icon_png((230, 230, 230)))

    lib = ext_dir / "lib"
    lib.mkdir(exist_ok=True)
    for helper in ("dbcompat.py", "dbui.py", "dbcsv.py", "dbtheme.py", "dbtheme.xaml",
                   "dbpick.py", "dbpick.xaml", "dbprogress.py", "dbprogress.xaml",
                   "dbresult.py", "dbresult.xaml", "dbjob.py", "dbjob.xaml", "dbxl.py", "dbreport.py", "dbsheet.py"):      # shared helpers, always the same set
        new, target = (ASSETS / helper).read_text(encoding="utf-8"), lib / helper
        if target.exists() and target.read_text(encoding="utf-8") != new:      # an older one lacks what new tools call
            (lib / (helper + ".bak")).write_text(target.read_text(encoding="utf-8"), encoding="utf-8")
            print("Updated lib/%s (the old one is %s.bak)" % (helper, helper))
        target.write_text(new, encoding="utf-8")

    print("Created %s" % (button_dir / "script.py"))
    if args.kind in JOBS:
        print("It is a complete tool: change only what the request needs. lib/ needs no change and no reading.")
        print("\n" + script_text)
        print("Tell the user what applies:")
        for line in TELL[args.kind]:
            print("  - " + line)
        print("The tooltip is in bundle.yaml (--tooltip); --extension and --tab name the ribbon tab.")
    print("When the script is ready:  python %s \"%s\"" % (Path(__file__).with_name("db_finish.py"), args.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
