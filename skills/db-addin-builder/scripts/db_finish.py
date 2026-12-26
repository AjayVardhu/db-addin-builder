#!/usr/bin/env python3
# db-check: skip-file -- a Python 3 tool of this skill, not Revit code
"""Finish a pyRevit tool: run the safety check, prove the Revit calls, rehearse the newest button, zip the extension, print the install steps for the user.

  python db_finish.py <folder that holds the .extension folder> [--no-rehearsal]

Stops before the zip when a check finds an ERROR. Standard library only.
"""
import sys
import zipfile
from pathlib import Path

import db_api
import db_check
import db_rehearse


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    db_api.any_console()
    rehearsal = "--no-rehearsal" not in args
    args = [a for a in args if a != "--no-rehearsal"]
    if len(args) != 1 or args[0].startswith("-"):
        raise SystemExit(__doc__)
    folder = Path(args[0])
    if folder.suffix == ".extension":
        folder = folder.parent
    found = sorted(folder.glob("*.extension"))
    if not found:
        raise SystemExit("There is no .extension folder in %s" % folder)
    if db_check.main([str(path) for path in found]):
        print("Not packed: fix the errors above first.")
        return 1
    if db_api.check(db_api.Api(), [str(path) for path in found]):
        print("Not packed. ERROR: the call stops the tool in Revit; look up the right one with db_api.py <Type.Member>. "
              "NOT CHECKED: write the named line in the form Python 2 and 3 share.")
        return 1
    buttons = [p for extension in found for p in extension.rglob("*.pushbutton/*script.py")]
    if rehearsal and buttons:
        newest = max(buttons, key=lambda p: p.stat().st_mtime)
        if db_rehearse.quick(db_api.Api(), newest):
            print("Not packed. The whole report: db_rehearse.py \"%s\". If a finding is wrong here: --no-rehearsal, and say why." % newest)
            return 1
    for extension in found:
        target = folder / (extension.stem + ".zip")
        with zipfile.ZipFile(str(target), "w", zipfile.ZIP_DEFLATED) as packed:
            for path in sorted(extension.rglob("*")):
                if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".bak":
                    packed.write(str(path), path.relative_to(folder).as_posix())
        print("Packed %s" % target)
        tabs = [tab.stem for tab in extension.glob("*.tab")]
        print("\nInstall steps for the user:")
        print("  1. Unzip %s into a folder you keep, for example C:\\RevitTools, so that you have "
              "C:\\RevitTools\\%s." % (target.name, extension.name))
        print("  2. In Revit: pyRevit tab > Settings > Custom Extension Directories > add C:\\RevitTools.")
        print("  3. Save Settings and Reload. The tab '%s' appears. Try it on a copy of a model first."
              % "', '".join(tabs or [extension.stem]))
        print("  If %s is already there: keep a copy, then add the new .pushbutton folder and replace the "
              "files in lib with the new ones (they work with the older buttons too)." % extension.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
