"""Static check for benchmark v0.2 (benchmark/tasks-v0.2.md).

Usage: python benchmark/check_v2.py <task number> <file with the answer>

A PASS means the safe pattern is present and known-bad patterns are absent. It does not prove the
code works; the Revit run decides. The language rules come from the skill's own safety check
(scripts/db_check.py), so a fault it reports fails the task here too.
"""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "skills" / "db-addin-builder" / "scripts"))
import db_check  # noqa: E402

PY2 = {"py2-fstring", "py2-syntax", "py2-modules", "py2-call"}
COMMIT = {"pyrevit-unchecked-commit", "unchecked-commit"}

# lang: language for db_check (None: plain text answer)
# rules: db_check rule ids that fail the task
# require: patterns that must appear in the code (comments and string contents removed)
# require_text: patterns that must appear in the answer as written (for file paths and prose)
# one_undo: no transaction opened inside a loop
TASKS = {
    1: {"lang": "pyrevit", "rules": PY2 | {"hard-unit"},
        "require": [r"ConvertToInternalUnits|ConvertFromInternalUnits|UnitFormatUtils|AsValueString|"
                    r"UnitTypeId|parse_value|format_value"]},
    2: {"lang": "cs", "rules": {"element-id-int", "removed-api"},
        "require": [r"\blong\.(?:Try)?Parse|\bInt64\.(?:Try)?Parse|Convert\.ToInt64|\(long\)"]},
    3: {"lang": "cs", "rules": {"off-thread", "timer-dispatcher", "write-in-window-event", "modeless-no-event"},
        "require": [r"\.Raise\s*\(|\bIdling\b|\bSelectionChanged\b"]},
    4: {"lang": "pyrevit", "rules": PY2 | COMMIT | {"builtin-param-by-name", "transaction-in-loop"},
        "require": [r"BuiltInParameter\.ALL_MODEL_MARK|DOOR_NUMBER"]},
    5: {"lang": "pyrevit", "rules": PY2 | COMMIT | {"transaction-in-loop"},
        "require": [r"Committed"]},
    6: {"lang": "cs", "rules": COMMIT | {"transaction-in-loop"},
        "require": [r"IsWorkshared|GetCheckoutStatus|CheckoutElements",
                    r"GetCheckoutStatus|CheckoutElements", r"Committed"]},
    7: {"lang": "cs", "rules": {"pick-no-cancel", "pick-wrong-cancel-type"},
        "require": [r"OperationCanceledException"]},
    8: {"lang": "pyrevit", "rules": PY2 | {"transaction-in-loop"},
        "require": [r"ProgressBar", r"cancellable\s*=\s*True", r"\.cancelled"]},
    9: {"lang": None, "rules": set(),
        "require_text": [r"Program\s*Files[\\/]+Autodesk[\\/]+Revit[\\/]+Addins[\\/]+(?:2027|<year>|\{year\}|20XX|\[year\])"]},
    10: {"lang": "cs", "rules": {"removed-api"},
         "require": [r"GroupTypeId\.Data\b", r"SpecTypeId\.Boolean\.YesNo"]},
}


def check(task, text):
    spec = TASKS[task]
    problems = []
    if spec["lang"]:
        lang = spec["lang"]
        if lang == "pyrevit" and re.match(r"\s*#!\s*python3", text):
            lang = "pyrevit-cpython"
        for item in db_check.check_text(text, lang):
            if item["rule"] in spec["rules"]:
                problems.append("db-check %s line %d: %s" % (item["rule"], item["line"], item["message"][:90]))
        bare = db_check.split_code(text, lang)[1]
        for pattern in spec.get("require", []):
            if not re.search(pattern, bare):
                problems.append("missing: " + pattern)
    for pattern in spec.get("require_text", []):
        if not re.search(pattern, text, re.I):
            problems.append("missing: " + pattern)
    return problems


def main():
    if len(sys.argv) != 3 or not sys.argv[1].isdigit() or int(sys.argv[1]) not in TASKS:
        print(__doc__)
        return 2
    problems = check(int(sys.argv[1]), Path(sys.argv[2]).read_text(encoding="utf-8"))
    if problems:
        print("STATIC FAIL")
        for p in problems:
            print("  - " + p)
        return 1
    print("STATIC PASS (now run the Revit check)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
