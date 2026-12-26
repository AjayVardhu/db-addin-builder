#!/usr/bin/env python3
# db-check: skip-file -- a Python 3 tool of this skill, not Revit code
"""Create a pyRevit button that already follows the db.Addin Builder rule cards.

Copies tested starter files instead of writing them from scratch. Standard library only.

  python db_new_pyrevit.py --out <folder> --button "Door Audit" --kind read
  python db_new_pyrevit.py --out <folder> --button "Mark Checked" --kind write \
      --extension MyTools --tab MyTools --panel QA --author "Your Name"

--kind job    many items, one new value each: rename, number, set, create from a list. Inputs, preview,
              progress, one undo step and the result are ready; you write three short functions
--kind read   a tool that reports and never changes the model (start here)
--kind write  a tool that changes a parameter: one undo step, skip report, confirmation
--kind window a tool with its own dialog: scope, one input, preview, OK and Cancel, then the
              same safe write. The dialog remembers the last value.

Creates <out>/<Extension>.extension/<Tab>.tab/<Panel>.panel/<Button>.pushbutton/
with script.py, bundle.yaml, icon.png, icon.dark.png (and ui.xaml for --kind window), and
the shared helpers in lib/ at the extension root: dbcompat, dbui, dbcsv, dbtheme, dbpick, dbprogress,
dbresult, dbjob and dbxl (.py, with a .xaml for each one that draws).
An existing button folder is never overwritten.
"""
import argparse
import re
import struct
import sys
import zlib
from pathlib import Path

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
    parser.add_argument("--kind", choices=("job", "read", "write", "window"), default="read")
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
    tooltip = args.tooltip or (
        "Lists elements with an empty parameter. Reads only; the model is not changed." if args.kind == "read"
        else "Sets a text parameter on the selected elements. One undo step. Reports what was skipped."
        if args.kind in ("write", "job")
        else "Opens a dialog to set a text parameter on the selected elements, with a preview. One undo step.")

    ext_dir = Path(args.out) / (extension + ".extension")
    button_dir = ext_dir / (tab + ".tab") / (panel + ".panel") / (button + ".pushbutton")
    if button_dir.exists():
        raise SystemExit("Already exists, nothing was changed: %s" % button_dir)
    button_dir.mkdir(parents=True)

    def quoted(text):
        return text.replace("\\", "\\\\").replace('"', '\\"')

    template = (ASSETS / (args.kind + "_script.py")).read_text(encoding="utf-8")
    script_text = template.replace("__TITLE__", quoted(button)).replace("__TOOLTIP__", tooltip.replace('"""', "'''"))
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
                   "dbresult.py", "dbresult.xaml", "dbjob.py", "dbjob.xaml", "dbxl.py"):      # shared helpers; an existing copy is kept
        if not (lib / helper).exists():
            (lib / helper).write_text((ASSETS / helper).read_text(encoding="utf-8"), encoding="utf-8")

    print("Created %s" % button_dir)
    print("")
    print("Next steps in Revit:")
    print("  1. pyRevit tab > Settings > Custom Extension Directories > add: %s" % Path(args.out).resolve())
    print("  2. Save Settings and Reload. A '%s' tab appears with the '%s' button." % (tab, button))
    print("  3. Try it on a copy of a model first.")
    print("")
    print("To change the tool, edit: %s" % (button_dir / "script.py"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
