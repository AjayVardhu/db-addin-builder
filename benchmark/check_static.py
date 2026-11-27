"""First-pass static check for the db.Addin Builder benchmark.

Usage: python benchmark/check_static.py <task number> <file with the generated code>

A PASS means the safe pattern is present and known-bad patterns are absent.
It does not prove the code works. The Revit run decides.
"""
import re
import sys
from pathlib import Path

# Each task: patterns that must appear (every one), and patterns that must not.
API_OFF_THREAD = r"Task\.Run|BackgroundWorker|new\s+Thread\s*\("
HARD_UNIT = r"304\.8|0\.3048|0\.00328|3\.2808|/\s*12\.0\b"
PY2_BREAKERS = r"""\bf["']|\bnonlocal\b|\bpathlib\b|\bimport\s+(numpy|pandas)\b|\)\s*->\s*\w"""
FAKE_FORMS = (r"forms\.(?!alert\b|SelectFromList\b|ask_for_string\b|CommandSwitchWindow\b|"
              r"pick_file\b|save_file\b|select_sheets\b|select_views\b|ProgressBar\b|"
              r"WPFWindow\b|ask_for_one_item\b|pick_folder\b)\w+")
ONE_UNDO = r"TransactionGroup|Assimilate"

TASKS = {
    1: {"require": [r"IExternalEventHandler", r"ExternalEvent\.Create", r"\.Raise\s*\("],
        "forbid": [API_OFF_THREAD]},
    2: {"require": [r"IExternalEventHandler", r"ExternalEvent\.Create", r"\.Raise\s*\("],
        "forbid": [PY2_BREAKERS, FAKE_FORMS]},
    3: {"require": [r"Transaction"], "forbid": [], "single_transaction": True},
    4: {"require": [r"ConvertToInternalUnits|UnitFormatUtils\.TryParse"],
        "forbid": [HARD_UNIT, r"DisplayUnitType"]},
    5: {"require": [r"ConvertToInternalUnits|UnitFormatUtils\.TryParse"],
        "forbid": [HARD_UNIT, r"DisplayUnitType", PY2_BREAKERS, FAKE_FORMS]},
    6: {"require": [r"IFailuresPreprocessor", r"DeleteWarning", r"SetFailuresPreprocessor"],
        "forbid": [], "single_transaction": True},
    7: {"require": [r"IsWorkshared", r"GetCheckoutStatus"],
        "forbid": [PY2_BREAKERS, FAKE_FORMS], "single_transaction": True},
    8: {"require": [r"ProgressBar", r"cancellable\s*=\s*True", r"\.cancelled"],
        "forbid": [PY2_BREAKERS, FAKE_FORMS, API_OFF_THREAD], "single_transaction": True},
    9: {"require": [r"net48", r"net8\.0-windows", r"\.Value\b"],
        "forbid": [r"IntegerValue", r"<Private>\s*true\s*</Private>"]},
    10: {"require": [r"Transaction", r"forms\.(SelectFromList|select_sheets)"],
         "forbid": [PY2_BREAKERS, FAKE_FORMS], "single_transaction": True},
}


def transaction_in_loop(code):
    """True when a transaction is opened on a line indented deeper than a loop above it."""
    lines = code.splitlines()
    loops = []  # indents of open loops
    for line in lines:
        if not line.strip() or line.strip() == "{":
            continue
        indent = len(line) - len(line.lstrip())
        loops = [i for i in loops if i < indent]
        opens = re.search(r"new\s+Transaction\s*\(|\bTransaction\s*\(\s*[\"'\w]", line)
        if opens and "TransactionGroup" not in line and loops:
            return True
        if re.match(r"\s*(for|foreach|while)\b", line):
            loops.append(indent)
    return False


def check(task, code):
    spec = TASKS[task]
    problems = []
    for pattern in spec["require"]:
        if not re.search(pattern, code):
            problems.append("missing: " + pattern)
    for pattern in spec["forbid"]:
        found = re.search(pattern, code)
        if found:
            problems.append("found unsafe: " + found.group(0))
    if spec.get("single_transaction") and transaction_in_loop(code):
        if not re.search(ONE_UNDO, code):
            problems.append("transaction opened inside a loop without a TransactionGroup")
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
