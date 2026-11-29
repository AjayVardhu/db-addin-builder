#!/usr/bin/env python3
# db-check: skip-file -- a Python 3 tool of this repository, not Revit code
"""Build the pyRevit test extension used for the Revit test sessions.

  python tools/make_test_extension.py --out <folder>

Creates <folder>/MyTools.extension with one button per test, from the starter generator and
the scripts in revit-tests/. Unzip or copy it so that D:\\pyRevit-Extensions\\MyTools.extension
exists (replace the old folder). The steps for each button are in revit-tests/TEST-SESSION.md.
"""
import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GENERATOR = ROOT / "skills" / "db-addin-builder" / "scripts" / "db_new_pyrevit.py"
TESTS = ROOT / "revit-tests"

# button name -> (starter kind, script to put in place of the starter's or None, tooltip or None)
BUTTONS = [
    ("Doors Without Mark", "read", None, None),
    ("Set Comments", "write", None, None),
    ("Move Up", "read", TESTS / "move_up_script.py", "Card 3 test: moves the selection up by a typed distance."),
    ("Pick Esc Test", "read", TESTS / "pick_esc_script.py", "Card 9 test: what Esc does during a pick. Changes nothing."),
    ("Doors To CSV", "read", TESTS / "csv_exchange" / "export_script.py", "Writes the doors to a CSV file for Excel. Changes nothing."),
    ("Doors From CSV", "read", TESTS / "csv_exchange" / "import_script.py", "Reads the edited CSV file and writes only the cells that changed."),
    ("Modeless A", "read", "modeless-a", "Card 1 test A: modeless window as the card is written."),
    ("Modeless B", "read", "modeless-b", "Card 1 test B: the same with a persistent engine."),
]


def main(argv=None):
    parser = argparse.ArgumentParser(description="Build the pyRevit test extension.")
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    out = Path(args.out)
    panel = out / "MyTools.extension" / "MyTools.tab" / "Tests.panel"
    if (out / "MyTools.extension").exists():
        raise SystemExit("Already exists, nothing was changed: %s" % (out / "MyTools.extension"))

    for name, kind, script, tooltip in BUTTONS:
        subprocess.run([sys.executable, str(GENERATOR), "--out", str(out), "--panel", "Tests",
                        "--button", name, "--kind", kind], check=True, stdout=subprocess.DEVNULL)
        button = panel / (name + ".pushbutton")
        if isinstance(script, Path):
            shutil.copyfile(str(script), str(button / "script.py"))
        elif script in ("modeless-a", "modeless-b"):
            source = (TESTS / "card1_modeless" / "script.py").read_text(encoding="utf-8")
            if "#__ENGINE_LINE__" not in source:
                raise SystemExit("revit-tests/card1_modeless/script.py has no #__ENGINE_LINE__ marker")
            line = "# test A: no engine line" if script == "modeless-a" else "__persistentengine__ = True"
            (button / "script.py").write_text(source.replace("#__ENGINE_LINE__", line), encoding="utf-8")
            shutil.copyfile(str(TESTS / "card1_modeless" / "ui.xaml"), str(button / "ui.xaml"))
        if tooltip:
            (button / "bundle.yaml").write_text('title: "%s"\ntooltip: "%s"\n' % (name, tooltip), encoding="utf-8")

    shutil.copyfile(str(TESTS / "TEST-SESSION.md"), str(out / "TEST-SESSION.md"))
    print("Built %s with %d buttons." % (out / "MyTools.extension", len(BUTTONS)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
