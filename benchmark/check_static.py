"""First-pass static check for the db.Addin Builder benchmark.

Usage: python benchmark/check_static.py <task number> <file with the generated code>

A PASS means the safe pattern is present and known-bad patterns are absent.
It does not prove the code works. The Revit run decides.

Comments and docstrings are removed before matching, so a note such as
"do not use IntegerValue" neither fails nor passes a task.
"""
import io
import re
import sys
import tokenize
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
    7: {"require": [r"IsWorkshared", r"GetCheckoutStatus|CheckoutElements"],
        "forbid": [PY2_BREAKERS, FAKE_FORMS], "single_transaction": True},
    8: {"require": [r"ProgressBar", r"cancellable\s*=\s*True", r"\.cancelled"],
        "forbid": [PY2_BREAKERS, FAKE_FORMS, API_OFF_THREAD], "single_transaction": True},
    9: {"require": [r"net48", r"net8\.0-windows", r"\.Value\b"],
        "forbid": [r"IntegerValue", r"<Private>\s*true\s*</Private>"]},
    10: {"require": [r"Transaction", r"forms\.(SelectFromList|select_sheets)"],
         "forbid": [PY2_BREAKERS, FAKE_FORMS], "single_transaction": True},
}


PYTHON_TASKS = {2, 5, 7, 8, 10}


def strip_python(code):
    """Python with comments and docstrings blanked, using the tokenizer so that
    a '#' or a triple quote inside an ordinary string is left alone."""
    lines = code.splitlines()
    spans = []  # (start row, start col, end row, end col), rows from 1
    previous = tokenize.NEWLINE
    try:
        for tok in tokenize.generate_tokens(io.StringIO(code).readline):
            if tok.type == tokenize.COMMENT:
                spans.append(tok.start + tok.end)
            elif tok.type == tokenize.STRING and previous in (
                    tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT):
                spans.append(tok.start + tok.end)  # a string standing alone: a docstring
            if tok.type not in (tokenize.NL, tokenize.COMMENT):
                previous = tok.type
    except (tokenize.TokenError, IndentationError, SyntaxError):
        pass  # not valid Python to the end: keep what was found so far
    for r1, c1, r2, c2 in reversed(spans):
        if r1 == r2:
            lines[r1 - 1] = lines[r1 - 1][:c1] + lines[r1 - 1][c2:]
        else:
            lines[r1 - 1] = lines[r1 - 1][:c1]
            for row in range(r1, r2 - 1):
                lines[row] = ""
            lines[r2 - 1] = lines[r2 - 1][c2:]
    return "\n".join(lines)


def strip_comments(task, code):
    """Code with comments and docstrings blanked. Line count and indentation are kept."""
    def blank(match):
        return "\n" * match.group(0).count("\n")

    if task in PYTHON_TASKS:
        return strip_python(code)

    # C#, .csproj and .addin
    code = re.sub(r"/\*[\s\S]*?\*/", blank, code)
    code = re.sub(r"<!--[\s\S]*?-->", blank, code)
    return "\n".join(re.sub(r"(?<!:)//.*$", "", line) for line in code.splitlines())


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
    code = strip_comments(task, code)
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
