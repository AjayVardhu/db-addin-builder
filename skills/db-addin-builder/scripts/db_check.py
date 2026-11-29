#!/usr/bin/env python3
# db-check: skip-file -- a Python 3 tool of this skill, not Revit code
"""db.Addin Builder safety check.

Scans Revit tool code for faults that run fine on paper and fail inside Revit.
Standard library only. Python 3.8 or later.

  python db_check.py <file or folder> [more paths]     check files (.py .cs .csproj .dyn)
  python db_check.py - --lang pyrevit < pasted.py      check pasted code from standard input
  python db_check.py <path> --json                     machine-readable output
  python db_check.py <path> --github                   GitHub Actions annotations on the changed lines
  python db_check.py <path> --revit-only               leave out files that do not mention Revit at all
  python db_check.py --rules-md                        print the rules as a Markdown checklist

Languages for --lang: pyrevit, pyrevit-cpython, dynamo, cs
Exit code: 1 when any ERROR is found (or any WARN with --strict), otherwise 0.

To accept a finding after review, name the rule in a comment on that line or the line above:
  t.Commit()  # db-check: ignore pyrevit-unchecked-commit -- result checked by caller
  // db-check: ignore heavy-startup -- licence file is local and tiny
A whole file: "db-check: ignore-file <rule>". The rule id is required; suppressed findings are counted
in the summary so a reviewer can see them. A file that is not Revit code at all (a build script, a test
helper): "db-check: skip-file"; skipped files are listed in the summary.

A clean result means none of these known faults were found.
It does not prove the tool works in Revit.
"""
import argparse
import json
import re
import sys
from pathlib import Path

PY = ("pyrevit", "pyrevit-cpython", "dynamo")
PYREVIT = ("pyrevit", "pyrevit-cpython")
ALL = PY + ("cs",)

FORMS_OK = set("""alert alert_ifnot SelectFromList ask_for_string ask_for_unique_string ask_for_one_item
ask_for_date ask_for_color ask_to_use_selected CommandSwitchWindow GetValueWindow SearchPrompt
pick_file pick_folder save_file pick_excel_file save_excel_file select_sheets select_views
select_levels select_revisions select_titleblocks select_viewtemplates select_schedules
select_open_docs select_parameters select_family_parameters select_swatch select_image
ProgressBar WPFWindow WarningBar toast inform_wip check_workshared check_selection
check_modelview check_modeldoc check_familydoc check_viewtype TemplateListItem
TemplateUserInputWindow ParamDef SheetOption ViewOption""".split())

# id, card, severity, languages, line pattern, message, fix, file-level "unless" pattern
LINE_RULES = [
    ("hard-unit", "3 Units", "ERROR", ALL,
     r"(?<![\w.])(304\.8|0\.3048|3\.2808\d*|0\.00328\d*)(?![\w.])",
     "Hard-coded unit factor. This is wrong in any project that is not in the assumed unit.",
     "Convert with UnitUtils.ConvertToInternalUnits / ConvertFromInternalUnits using the document's own unit.", None),
    ("removed-units-api", "3 Units", "ERROR", ALL,
     r"\bDisplayUnitType\b|\bUnitType\.UT_|\bDUT_[A-Z]",
     "Uses the old units API, removed in Revit 2022.",
     "Use SpecTypeId / UnitTypeId (ForgeTypeId). See references/units.md.", None),
    ("off-thread", "1 Threading", "ERROR", ALL,
     r"\bTask\.Run\b|\bBackgroundWorker\b|\bnew\s+Thread\s*\(|\bThreadPool\b|\bthreading\.Thread\b",
     "Work is started on another thread. The Revit API must only be called on Revit's own thread.",
     "Keep Revit API calls in the command or an IExternalEventHandler. See references/threading.md.", None),
    ("element-id-int", "7 Versions", "WARN", ALL,
     r"\bIntegerValue\b",
     "ElementId.IntegerValue is deprecated since Revit 2024, removed in Revit 2026, and fails on large ids.",
     "Use .Value, or one compatibility helper if 2023 or older is supported. See references/version-matrix.md.",
     r"is_newer_than|hasattr\([^)]*[\"']Value[\"']|#if\s"),
    ("static-document", "A3 Architecture", "ERROR", ("cs",),
     r"\bstatic\s+(?:readonly\s+)?(?:Document|UIDocument|UIApplication|Element|View)\s+\w+\s*[;={]",
     "A Revit document or element is kept in a static field. It goes stale when the user switches or closes projects.",
     "Take the document from the command's arguments each run; store ElementId, not Element.", None),
    ("unnamed-transaction", "2 Transactions", "WARN", ("cs",),
     r"new\s+Transaction\s*\(\s*\w+\s*\)|new\s+Transaction\s*\(\s*\w+\s*,\s*\"(?:t|T|tx|test|Test|Transaction|transaction)?\"\s*\)",
     "Transaction has no meaningful name. The name is what the user sees in the Undo list.",
     "Name it for what the user did, in Revit terms, for example \"Renumber doors\".", None),
    ("raw-exception", "UX", "WARN", ("cs",),
     r"TaskDialog\.Show\s*\([^;]*\b\w+\.(?:ToString\s*\(\s*\)|StackTrace)",
     "A raw exception or stack trace is shown to the user.",
     "Show a short message naming the elements and the next action; write details to a log.", None),
    ("py2-fstring", "8 pyRevit", "ERROR", ("pyrevit",),
     r"(?<![\w\"'])[fF][rR]?(\"|')",
     "f-string. The default pyRevit engine (IronPython 2.7) cannot run it.",
     "Use \"...{}\".format(value), or switch the script to CPython with '#! python3' on line 1.", None),
    ("py2-syntax", "8 pyRevit", "ERROR", ("pyrevit",),
     r"\bnonlocal\b|^\s*def\s+\w+\s*\([^)]*\)\s*->|^\s*def\s+\w+\s*\([^)]*:\s*\w[^)=]*\)|^\s*async\s+def\b|\bawait\s",
     "Python 3 only syntax. The default pyRevit engine (IronPython 2.7) cannot run it.",
     "Remove type hints, nonlocal and async, or switch the script to CPython with '#! python3'.", None),
    ("py2-modules", "8 pyRevit", "ERROR", ("pyrevit",),
     r"^\s*(?:import|from)\s+(?:pathlib|numpy|pandas|dataclasses|typing|asyncio|requests)\b",
     "This module is not available in the default pyRevit engine (IronPython 2.7).",
     "Use os.path and the .NET libraries, or switch the script to CPython with '#! python3'.", None),
    ("host-version-compare", "8 pyRevit", "ERROR", PYREVIT,
     r"(?<!int\()HOST_APP\.version\s*(?:[<>]=?|[!=]=)\s*\d|\d\s*(?:[<>]=?|[!=]=)\s*HOST_APP\.version\b",
     "HOST_APP.version is text and is compared with a number. In IronPython 2.7 the result is silently wrong.",
     "Use HOST_APP.is_newer_than(2023) / is_older_than(2024), or int(HOST_APP.version).", None),
    ("pyrevit-unchecked-commit", "2 Transactions", "WARN", PYREVIT,
     r"\brevit\.Transaction\s*\(",
     "pyRevit's 'with revit.Transaction(...)' does not tell the script when Revit refuses the commit, "
     "so the tool can report changes Revit did not keep.",
     "Open DB.Transaction yourself and check Commit() returns TransactionStatus.Committed before reporting. "
     "See references/transactions.md.", r"\.committed\b"),
    ("builtin-param-by-name", "Rule 11 Languages", "WARN", ALL,
     r"LookupParameter\s*\(\s*[\"'](Mark|Comments|Type Mark|Type Comments|Level|Base Level|Top Level|Area|Volume|Length|Width|Height|Description|Phase Created|Phase Demolished|Family|Type|Family and Type|Workset|Sheet Number|Sheet Name)[\"']",
     "Revit's own parameter looked up by its English name. Revit translates these names, so the tool finds "
     "nothing in Revit in another language.",
     "Use the BuiltInParameter (C# get_Parameter(BuiltInParameter.X), pyRevit dbcompat.find_param(el, DB.BuiltInParameter.X)).",
     None),
    ("dynamo-pyrevit", "no-install", "ERROR", ("dynamo",),
     r"^\s*(?:import|from)\s+pyrevit\b",
     "pyrevit is imported in a Dynamo script. It does not exist inside Dynamo.",
     "Use RevitServices (DocumentManager, TransactionManager). See references/no-install.md.", None),
    ("dynamo-own-transaction", "no-install", "WARN", ("dynamo",),
     r"(?<![A-Za-z])Transaction\s*\(",
     "A Transaction is opened directly in a Dynamo script.",
     "Use TransactionManager.Instance.EnsureInTransaction(doc) and TransactionTaskDone().", None),
]

FILE_RULES_DOC = [
    ("transaction-in-loop", "2 Transactions", "ERROR",
     "A transaction is opened inside a loop, so each element becomes its own Undo entry.",
     "Open one transaction around the loop, or wrap the steps in a TransactionGroup and Assimilate."),
    ("modeless-no-event", "1 Threading", "WARN",
     "A window is shown modeless (.Show()) and the file has no ExternalEvent. Its buttons cannot safely call the Revit API.",
     "Use ShowDialog()/show_dialog() if the window need not stay open, otherwise route work through ExternalEvent."),
    ("unknown-forms-member", "8 pyRevit", "WARN",
     "A pyrevit.forms member that is not on the confirmed list. Assistants often invent these.",
     "Check it exists in the installed pyRevit, or use a member listed in references/pyrevit.md."),
    ("dynamo-no-transaction", "no-install", "WARN",
     "A Dynamo script writes to the model without TransactionManager.",
     "Wrap writes in TransactionManager.Instance.EnsureInTransaction(doc) and TransactionTaskDone()."),
    ("heavy-startup", "A2 Architecture", "WARN",
     "OnStartup does file, network or dialog work. This slows Revit's start for every user.",
     "Create the ribbon only; load everything else when a command first runs."),
    ("pick-no-cancel", "9 Picking", "WARN",
     "The user is asked to pick in Revit and nothing in the file handles OperationCanceledException. "
     "Pressing Esc, the normal way to back out, ends in an error.",
     "Catch Autodesk.Revit.Exceptions.OperationCanceledException around the pick and stop quietly, "
     "or use pyRevit's revit.pick_element(), which returns None on Esc. See references/picking.md."),
    ("pick-wrong-cancel-type", "9 Picking", "WARN",
     "A pick is guarded by catch (OperationCanceledException) and the file does not import Autodesk.Revit.Exceptions. "
     "That name then means System.OperationCanceledException, an unrelated type, so Esc still ends in an error.",
     "Write catch (Autodesk.Revit.Exceptions.OperationCanceledException) in full. Accept this finding only if a "
     "global using brings in the Revit type. See references/picking.md."),
    ("collector-no-filter", "10 Speed", "ERROR",
     "A FilteredElementCollector is read or looped over with no filter applied. Revit throws "
     "\"The collector does not have a filter applied\".",
     "Add OfClass / OfCategory, or at least WhereElementIsNotElementType(). See references/speed.md."),
    ("collector-whole-model", "10 Speed", "WARN",
     "A FilteredElementCollector reads every element in the model, with no class or category filter. "
     "On a large model this is the slow part of the tool.",
     "Narrow it with OfCategory / OfClass, or search only the active view: "
     "FilteredElementCollector(doc, view.Id). See references/speed.md."),
    ("collector-in-loop", "10 Speed", "WARN",
     "A whole-model FilteredElementCollector is created inside a loop, so the model is searched once per element.",
     "Collect once before the loop and look the items up from a dictionary. See references/speed.md."),
    ("regenerate-in-loop", "10 Speed", "WARN",
     "doc.Regenerate() is called inside a loop. Each call makes Revit recalculate everything the changes "
     "so far affect.",
     "Make all the changes first and regenerate once, only if the next step reads the new geometry. "
     "Commit regenerates by itself. See references/speed.md."),
    ("workshared-unchecked", "5 Worksharing", "NOTE",
     "The tool writes to elements and never checks worksharing ownership.",
     "If models may be workshared, check WorksharingUtils.GetCheckoutStatus and report skipped elements."),
    ("revitapi-copied", "7 Versions", "WARN",
     "A RevitAPI reference is not marked Private=false, so RevitAPI.dll may be copied next to the add-in.",
     "Add <Private>false</Private> to the RevitAPI and RevitAPIUI references."),
]
FILE_RULE = {r[0]: r for r in FILE_RULES_DOC}

TXN = r"(?<![A-Za-z])Transaction\s*\("
WRITES = r"\.Set\s*\(|\.Delete\s*\(|\bCreate\.\w+\s*\(|ElementTransformUtils\.\w+\s*\("


# What marks a file as Revit code, for --revit-only.
REVIT_CODE = r"Autodesk\.Revit|\bpyrevit\b|RevitServices|RevitAPI|__revit__|\bRevitNodes\b"


def detect(path, text):
    suffix = path.suffix.lower() if path else ""
    if suffix == ".cs":
        return "cs"
    if suffix == ".csproj":
        return "csproj"
    if re.search(r"RevitServices|DocumentManager\.Instance", text):
        return "dynamo"
    first = text.lstrip().splitlines()[0] if text.strip() else ""
    return "pyrevit-cpython" if re.match(r"#!\s*python3", first) else "pyrevit"


def clean_lines(text, lang):
    """Lines with whole-line comments blanked, so rules do not fire on commentary."""
    out = []
    for line in text.splitlines():
        stripped = line.strip()
        if lang == "cs":
            if stripped.startswith("//") or stripped.startswith("*") or stripped.startswith("/*"):
                line = ""
            else:
                line = re.sub(r"(?<!:)//.*$", "", line)
        elif stripped.startswith("#") and not stripped.startswith("#!"):
            line = ""
        out.append(line)
    return out


def lines_in_loops(lines, lang, pattern):
    """Numbers of the lines inside a for/while loop that match pattern."""
    loop_re = r"\s*(for|foreach|while)\b" if lang == "cs" else r"\s*(for|while)\b.*:\s*(#.*)?$"
    loops, hits = [], []
    for number, line in enumerate(lines, 1):
        if not line.strip() or line.strip() == "{":
            continue
        indent = len(line) - len(line.lstrip())
        loops = [i for i in loops if i < indent]
        if loops and re.search(pattern, line):
            hits.append(number)
        if re.match(loop_re, line):
            loops.append(indent)
    return hits


def transaction_in_loop(lines, lang):
    return lines_in_loops(lines, lang, TXN)


PICKS = r"\.(?:PickObjects?|PickPoint|PickBox|PickElementsByRectangle)\s*\("
COLLECTOR = r"\bFilteredElementCollector\s*\("
# Collector methods that narrow the search by class, category or another real filter.
NARROWS = (r"\.(?:OfClass|OfCategory|OfCategoryId|WherePasses|OwnedByView|ContainedInDesignOption|"
           r"WhereElementIsCurveDriven|WhereElementIsViewIndependent|IntersectWith)\b")
# Any filter at all, including the two that only split types from instances.
ANY_FILTER = NARROWS.replace(r")\b", r"|WhereElementIsNotElementType|WhereElementIsElementType|Excluding|UnionWith)\b")
READS = (r"\.(?:ToElements|ToElementIds|FirstElement|FirstElementId|GetElementCount|GetElementIterator|"
         r"OfType|Cast|Where|Select|ToList|First|FirstOrDefault|Any|Count)\b")


def without_text(code, lang):
    """The code with the inside of string literals and trailing comments blanked, line count kept,
    so words inside a message or a comment neither raise nor hide a finding."""
    def blank(match):
        return re.sub(r"[^\n]", " ", match.group(0))
    if lang != "cs":
        code = re.sub(r'("""|\'\'\')[\s\S]*?\1', blank, code)
    code = re.sub(r'"(?:\\.|[^"\\\n])*"', blank, code)
    code = re.sub(r"'(?:\\.|[^'\\\n])*'", blank, code)
    if lang != "cs":
        code = re.sub(r"#[^\n]*", blank, code)
    return code


def collectors(code):
    """Each FilteredElementCollector(...) in the code: (line, argument count, variable name or None,
    the chain of calls that follows it in the same statement)."""
    found = []
    for match in re.finditer(COLLECTOR, code):
        depth, i, args = 1, match.end(), 1
        start = i
        while i < len(code) and depth:
            char = code[i]
            if char in "([":
                depth += 1
            elif char in ")]":
                depth -= 1
            elif char == "," and depth == 1:
                args += 1
            i += 1
        if not code[start:i - 1].strip():
            args = 0
        chain_start = i
        while i < len(code):                       # follow .Method(...) links, across line breaks
            link = re.match(r"[\s\\]*\.\s*\w+", code[i:])
            if not link:
                break
            i += link.end()
            call = re.match(r"\s*(?:<[^>()]*>)?\s*\(", code[i:])
            if call:
                depth, i = 1, i + call.end()
                while i < len(code) and depth:
                    depth += {"(": 1, ")": -1}.get(code[i], 0)
                    i += 1
        line_start = code.rfind("\n", 0, match.start()) + 1
        named = re.match(r"\s*(?:[\w.<>\[\]]+\s+)?(\w+)\s*=\s*(?:new\s+)?(?:[\w.]+\.)?$",
                         code[line_start:match.start()])
        found.append((code.count("\n", 0, match.start()) + 1, args, named.group(1) if named else None,
                      code[chain_start:i]))
    return found


def body_after(text, marker):
    """Text of the brace block that follows the first match of marker (C#)."""
    found = re.search(marker, text)
    if not found:
        return ""
    start = text.find("{", found.end())
    if start < 0:
        return ""
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[start:i]
    return text[start:]


def finding(rule_id, card, severity, line, message, fix):
    return {"rule": rule_id, "card": card, "severity": severity, "line": line, "message": message, "fix": fix}


def file_finding(rule_id, line=0):
    _, card, severity, message, fix = FILE_RULE[rule_id]
    return finding(rule_id, card, severity, line, message, fix)


IGNORE = re.compile(r"db-check:\s*ignore(-file)?\s+([A-Za-z0-9_,\- ]+)")


def ignored_rules(raw_line):
    """Rule ids named in a db-check ignore comment on this line, and whether it is file-wide."""
    found = IGNORE.search(raw_line)
    if not found:
        return set(), False
    rules = {r.strip() for r in re.split(r"[,\s]+", found.group(2).split("--")[0]) if r.strip()}
    return rules, bool(found.group(1))


def apply_ignores(text, results):
    """Split findings into (kept, suppressed) using db-check ignore comments in the original text."""
    raw = text.splitlines()
    file_wide = set()
    for line in raw:
        rules, whole = ignored_rules(line)
        if whole:
            file_wide |= rules
    kept, suppressed = [], []
    for item in results:
        rules = set(file_wide)
        if item["line"]:
            for number in (item["line"], item["line"] - 1):
                if 1 <= number <= len(raw):
                    line_rules, whole = ignored_rules(raw[number - 1])
                    if not whole and (number == item["line"] or raw[number - 1].strip().startswith(("#", "//"))):
                        rules |= line_rules
        (suppressed if item["rule"] in rules else kept).append(item)
    return kept, suppressed


def check_text(text, lang, suppressed=None):
    """Findings for one file. Findings accepted with a db-check ignore comment go to `suppressed`."""
    results = []
    if lang == "csproj":
        for block in re.findall(r"<Reference\s+Include=\"RevitAPI(?:UI)?\"[^>]*?(?:/>|>.*?</Reference>)", text, re.S):
            if not re.search(r"<Private>\s*false\s*</Private>", block, re.I):
                results.append(file_finding("revitapi-copied"))
                break
        return results

    lines = clean_lines(text, lang)
    code = "\n".join(lines)

    for rule_id, card, severity, langs, pattern, message, fix, unless in LINE_RULES:
        if lang not in langs:
            continue
        if unless and re.search(unless, code):
            continue
        for number, line in enumerate(lines, 1):
            if re.search(pattern, line):
                results.append(finding(rule_id, card, severity, number, message, fix))

    if lang != "dynamo" and not re.search(r"TransactionGroup|Assimilate", code):
        for number in transaction_in_loop(lines, lang):
            results.append(file_finding("transaction-in-loop", number))

    if not re.search(r"ExternalEvent", code):
        show = r"\.Show\s*\(\s*\)" if lang == "cs" else r"\.show\s*\(\s*\)"
        # Revit's own TaskDialog is modal: dialog.Show() on one is not a modeless window.
        task_dialogs = set(re.findall(r"\b(\w+)\s*=\s*(?:new\s+)?TaskDialog\s*\(", code))
        for number, line in enumerate(lines, 1):
            found = re.search(r"(\w+)?" + show, line)
            if not found:
                continue
            if found.group(1) in task_dialogs or "TaskDialogResult" in line:
                continue
            results.append(file_finding("modeless-no-event", number))

    bare = without_text(code, lang)
    bare_lines = bare.split("\n")
    picks = [number for number, line in enumerate(bare_lines, 1) if re.search(PICKS, line)]
    if picks and not re.search(r"OperationCanceledException", bare):
        for number in picks:
            results.append(file_finding("pick-no-cancel", number))
    if picks and lang == "cs" and not re.search(
            r"using\s+Autodesk\.Revit\.Exceptions\s*;|=\s*Autodesk\.Revit\.Exceptions\.OperationCanceledException\s*;", bare):
        for number, line in enumerate(bare_lines, 1):
            if re.search(r"catch\s*\(\s*(?:System\.)?OperationCanceledException\b", line):
                results.append(file_finding("pick-wrong-cancel-type", number))

    for number, args, name, chain in collectors(bare):
        on_name = r"\b%s\s*%s" % (re.escape(name), "%s") if name else None
        if not re.search(ANY_FILTER, chain):
            if re.search(READS, chain):
                results.append(file_finding("collector-no-filter", number))
            elif not chain.strip() and not name and re.search(
                    r"\b(?:in|list|sorted|len)\s*\(?\s*(?:new\s+)?(?:[\w.]+\.)?$", bare.split("\n")[number - 1][:
                        re.search(COLLECTOR, bare.split("\n")[number - 1]).start()]):
                results.append(file_finding("collector-no-filter", number))      # looped over directly
            elif name and not re.search(on_name % ANY_FILTER, bare) and (
                    re.search(on_name % READS, bare) or re.search(r"\bin\s+%s\s*[):]" % re.escape(name), bare)):
                results.append(file_finding("collector-no-filter", number))      # variable read, never filtered
            continue
        if args == 1 and not re.search(NARROWS, chain) and not (on_name and re.search(on_name % NARROWS, bare)):
            results.append(file_finding("collector-whole-model", number))
    for number in lines_in_loops(bare_lines, lang, COLLECTOR + r"\s*[\w.()]+\s*\)"):
        results.append(file_finding("collector-in-loop", number))
    for number in lines_in_loops(bare_lines, lang, r"\.Regenerate\s*\(\s*\)"):
        results.append(file_finding("regenerate-in-loop", number))

    if lang in PYREVIT:
        for number, line in enumerate(lines, 1):
            for name in re.findall(r"(?<![\w.])forms\.([A-Za-z_]\w*)", line):
                if name not in FORMS_OK:
                    item = file_finding("unknown-forms-member", number)
                    item["message"] = "forms.%s: %s" % (name, item["message"])
                    results.append(item)

    if lang == "dynamo" and re.search(WRITES, code) and not re.search(r"TransactionManager", code):
        results.append(file_finding("dynamo-no-transaction"))

    if lang == "cs" and re.search(r"IExternalApplication", code):
        startup = body_after(code, r"\bOnStartup\s*\(")
        if re.search(r"\bFile\.(Read|Open)|HttpClient|WebClient|WebRequest|TaskDialog\.Show|\.ShowDialog\s*\(|Thread\.Sleep", startup):
            results.append(file_finding("heavy-startup"))

    if re.search(WRITES, code) and re.search(r"\b(for|foreach|while)\b", code) \
            and not re.search(r"IsWorkshared|GetCheckoutStatus|[Ww]orkshar\w*\s*\(", code):
        results.append(file_finding("workshared-unchecked"))

    results, hidden = apply_ignores(text, results)
    if suppressed is not None:
        suppressed.extend(hidden)
    order = {"ERROR": 0, "WARN": 1, "NOTE": 2}
    return sorted(results, key=lambda r: (order[r["severity"]], r["line"]))


def dyn_scripts(text):
    """Python code of each Python Script node in a Dynamo .dyn file."""
    try:
        graph = json.loads(text)
    except ValueError:
        return []
    return [(node.get("Id", "?")[:8], node["Code"]) for node in graph.get("Nodes", [])
            if isinstance(node, dict) and isinstance(node.get("Code"), str)]


def gather(paths):
    files = []
    for raw in paths:
        path = Path(raw)
        if path.is_dir():
            for sub in sorted(path.rglob("*")):
                skip = {"bin", "obj", ".git", "node_modules", "__pycache__"} & set(sub.parts)
                if sub.is_file() and sub.suffix.lower() in (".py", ".cs", ".csproj", ".dyn") and not skip:
                    files.append(sub)
        elif path.is_file():
            files.append(path)
        else:
            print("Not found: %s" % raw, file=sys.stderr)
    return files


LANG_NAME = {"cs": "C#", "csproj": "C# project", "pyrevit": "pyRevit, IronPython 2.7",
             "pyrevit-cpython": "pyRevit, CPython", "dynamo": "Dynamo Python"}


def rules_markdown():
    rows = [(r[0], r[1], r[2], r[5], r[6]) for r in LINE_RULES] + \
           [(r[0], r[1], r[2], r[3], r[4]) for r in FILE_RULES_DOC]
    order = {"ERROR": 0, "WARN": 1, "NOTE": 2}
    rows.sort(key=lambda r: order[r[2]])
    out = ["# Safety check rules", "",
           "**Status:** Generated from scripts/db_check.py. Do not edit by hand; run `python scripts/db_check.py --rules-md`.", "",
           "These are the faults the safety check script looks for. When you can run code, run the script. "
           "When you cannot (a chat with no code execution), read the code against this list yourself before handing it over, "
           "and say that the check was done by reading, not by the script.", "",
           "| Level | Rule | Card | What is wrong | Fix |", "|---|---|---|---|---|"]
    for rule_id, card, severity, message, fix in rows:
        out.append("| %s | %s | %s | %s | %s |" % (severity, rule_id, card, message, fix))
    out += ["", "ERROR: fix before the user runs it. WARN: fix or explain why it is acceptable here. NOTE: mention if it applies.", "",
            "A clean result means none of these known faults were found. It does not prove the tool works in Revit."]
    return "\n".join(out) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description="db.Addin Builder safety check for Revit tool code.")
    parser.add_argument("paths", nargs="*", help="files or folders, or - for standard input")
    parser.add_argument("--lang", choices=ALL, help="language of pasted code when reading from -")
    parser.add_argument("--json", action="store_true", help="print JSON")
    parser.add_argument("--github", action="store_true", help="print GitHub Actions annotations")
    parser.add_argument("--strict", action="store_true", help="warnings also fail")
    parser.add_argument("--revit-only", action="store_true",
                        help="leave out files that do not mention Revit, pyRevit or Dynamo's Revit services "
                             "(for repositories that also hold other code)")
    parser.add_argument("--rules-md", action="store_true", help="print the rules as Markdown")
    args = parser.parse_args(argv)

    if args.rules_md:
        sys.stdout.write(rules_markdown())
        return 0
    if not args.paths:
        parser.print_help()
        return 2

    report, not_revit = [], []
    if args.paths == ["-"]:
        text = sys.stdin.read()
        lang = args.lang or detect(None, text)
        hidden = []
        report.append({"file": "pasted code", "language": lang, "findings": check_text(text, lang, hidden),
                       "suppressed": hidden})
    else:
        for path in gather(args.paths):
            text = path.read_text(encoding="utf-8", errors="replace")
            if path.suffix.lower() == ".dyn":
                for node_id, code in dyn_scripts(text):
                    hidden = []
                    report.append({"file": "%s [Python node %s]" % (path, node_id), "language": "dynamo",
                                   "findings": check_text(code, "dynamo", hidden), "suppressed": hidden})
                continue
            if re.search(r"db-check:\s*skip-file", text):
                report.append({"file": str(path), "language": None, "findings": [], "suppressed": [], "skipped": True})
                continue
            if args.revit_only and not re.search(REVIT_CODE, text):
                not_revit.append(str(path))
                continue
            lang = detect(path, text)
            hidden = []
            report.append({"file": str(path), "language": lang, "findings": check_text(text, lang, hidden),
                           "suppressed": hidden})

    counts = {"ERROR": 0, "WARN": 0, "NOTE": 0}
    for entry in report:
        for item in entry["findings"]:
            counts[item["severity"]] += 1

    counts["SUPPRESSED"] = sum(len(entry["suppressed"]) for entry in report)

    if args.json:
        print(json.dumps({"files": report, "counts": counts}, indent=2))
    elif args.github:
        level = {"ERROR": "error", "WARN": "warning", "NOTE": "notice"}
        for entry in report:
            for item in entry["findings"]:
                where = "file=%s" % entry["file"].split(" [")[0]
                if item["line"]:
                    where += ",line=%d" % item["line"]
                text = ("%s Fix: %s" % (item["message"], item["fix"])).replace("%", "%25").replace("\n", "%0A")
                print("::%s %s,title=db-check %s::%s" % (level[item["severity"]], where, item["rule"], text))
        print("db-check: %d error(s), %d warning(s), %d note(s), %d suppressed."
              % (counts["ERROR"], counts["WARN"], counts["NOTE"], counts["SUPPRESSED"]))
    else:
        print("db.Addin Builder safety check")
        for entry in report:
            if not entry["findings"]:
                continue
            print("\n%s  (%s)" % (entry["file"], LANG_NAME[entry["language"]]))
            for item in entry["findings"]:
                where = "line %d" % item["line"] if item["line"] else "file"
                print("  %-5s %s  [%s / %s]" % (item["severity"], where, item["card"], item["rule"]))
                print("        %s" % item["message"])
                print("        Fix: %s" % item["fix"])
        skipped = [entry["file"] for entry in report if entry.get("skipped")]
        print("\nChecked %d file(s): %d error(s), %d warning(s), %d note(s)."
              % (len(report) - len(skipped), counts["ERROR"], counts["WARN"], counts["NOTE"]))
        if skipped:
            print("Skipped as not Revit code (db-check: skip-file): %s" % ", ".join(skipped))
        if counts["SUPPRESSED"]:
            print("%d finding(s) accepted with db-check ignore comments:" % counts["SUPPRESSED"])
            for entry in report:
                for item in entry["suppressed"]:
                    print("  %s %s  [%s]" % (entry["file"], "line %d" % item["line"] if item["line"] else "file",
                                             item["rule"]))
        if not_revit:
            print("Left out, no Revit code in them (--revit-only): %d file(s)." % len(not_revit))
        if not report and not not_revit:
            print("No .py, .cs, .csproj or .dyn files found.")
        print("A clean result means none of these known faults were found. It does not prove the tool works in Revit.")

    if counts["ERROR"] or (args.strict and counts["WARN"]):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
