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
import ast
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
TemplateUserInputWindow ParamDef SheetOption ViewOption
WPFPanel register_dockable_panel is_registered_dockable_panel open_dockable_panel close_dockable_panel
toggle_dockable_panel get_dockable_panel
ask_for_number_slider show_balloon check_graphicalview WindowToggler TemplatePromptBar
LevelOption RevisionOption FamilyParamOption Reactive reactive
WPF_VISIBLE WPF_COLLAPSED WPF_HIDDEN XAML_FILES_DIR utils""".split())

# id, card, severity, languages, line pattern, message, fix, file-level "unless" pattern
LINE_RULES = [
    ("hard-unit", "3 Units", "ERROR", ALL,
     r"(?<![\w.])(304\.8|0\.3048|3\.2808\d*|0\.00328\d*|25\.4|0\.0254|0\.09290\d*|10\.7639\d*|"
     r"35\.314[67]\d*|0\.02831\d*|0\.3937\d*|39\.370\d*)(?![\w.])",
     "Hard-coded unit factor. This is wrong in any project that is not in the assumed unit.",
     "Convert with UnitUtils.ConvertToInternalUnits / ConvertFromInternalUnits using the document's own unit.", None),
    ("removed-units-api", "3 Units", "ERROR", ALL,
     r"\bDisplayUnitType\b|\bUnitType\.UT_|\bDUT_[A-Z]",
     "Uses the old units API, removed in Revit 2022.",
     "Use SpecTypeId / UnitTypeId (ForgeTypeId). See references/units.md.", None),
    ("off-thread", "1 Threading", "ERROR", ALL,
     r"\bTask\.Run\b|\bTask\.Factory\.StartNew\b|\bParallel\.(?:For|ForEach|Invoke)\b|\bBackgroundWorker\b|"
     r"\bnew\s+Thread\s*\(|\bThreadPool\b|\bthreading\.(?:Thread|Timer)\b|"
     r"\bSystem\.Threading\.Timer\b|\bSystem\.Timers\.Timer\b",
     "Work is started on another thread or a thread timer. The Revit API may only be called while Revit "
     "has handed control to the tool: in a command or in an external event.",
     "Keep Revit API calls in the command or an IExternalEventHandler. See references/threading.md.", None),
    ("timer-dispatcher", "1 Threading", "ERROR", ("cs",),
     r"\bDispatcherTimer\b|\bDispatcher\.(?:BeginInvoke|InvokeAsync)\b",
     "A DispatcherTimer or Dispatcher.BeginInvoke runs later, outside Revit's API context, and the file has no "
     "ExternalEvent or Idling handler to hand the Revit work to.",
     "Let the timer or dispatcher only update the window or call ExternalEvent.Raise(); do the Revit work in "
     "an IExternalEventHandler. See references/threading.md.", r"ExternalEvent|\bIdling\b"),
    ("element-id-int", "7 Versions", "WARN", ALL,
     r"\bIntegerValue\b",
     "ElementId.IntegerValue is deprecated since Revit 2024, removed in Revit 2026, and fails on large ids.",
     "Use .Value, or one compatibility helper if 2023 or older is supported. See references/version-matrix.md.",
     r"is_newer_than|is_older_than|hasattr\s*\("),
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
    ("unchecked-commit", "2 Transactions", "WARN", PYREVIT + ("cs",),
     r"^\s*[\w.\[\]]+\.(?:Commit|Assimilate)\s*\(\s*\)\s*;?\s*$",
     "The result of Commit() or Assimilate() is thrown away. When Revit refuses the change (a failure "
     "dialog, a rolled-back group) the tool still reports work Revit did not keep.",
     "Keep the result and report changes only when it is TransactionStatus.Committed. "
     "See references/transactions.md.", None),
    ("removed-api", "7 Versions", "WARN", ALL,
     r"\bParameterType\.|\.ParameterType\b|\bBuiltInParameterGroup\b|"
     r"\bnew\s+ElementId\s*\(\s*(?:\(\s*int\s*\)|int\.Parse|-?\d+\s*\))",
     "A Revit API member that later Revit years removed (ParameterType, BuiltInParameterGroup, the int "
     "ElementId constructor). The tool stops compiling or running in those years.",
     "Use Definition.GetDataType() / SpecTypeId, GroupTypeId, and new ElementId(long). Keep the old call only "
     "inside an #if for older years. See references/version-matrix.md.", None),
    ("inactive-symbol", "12 Families", "WARN", ALL,
     r"\bNewFamilyInstance\s*\(",
     "A family instance is placed and the file never activates the type. Revit refuses an inactive type "
     "with 'The symbol is not active'.",
     "Before placing, inside the transaction: if not symbol.IsActive, call symbol.Activate() and "
     "doc.Regenerate(). See references/families.md.", r"\bActivate\s*\("),
    ("ifc-export-no-transaction", "14 IFC export", "WARN", ALL,
     r"\bIFCExportOptions\s*\(",
     "IFC export needs an open transaction, and the file opens none. Revit stops with 'the document has no "
     "open transaction'.",
     "Open a transaction around doc.Export(...) and roll it back afterwards. See references/ifc-export.md.",
     r"\bTransaction\s*\("),
    ("shared-param-file-changed", "13 Shared parameters", "WARN", ALL,
     r"\.SharedParametersFilename\s*=(?!=)",
     "The tool changes the session's shared parameter file and the file never saves the old path, so the "
     "user's Manage > Shared Parameters setting is left pointing at the tool's file.",
     "Save Application.SharedParametersFilename first and put it back in finally. "
     "See references/shared-parameters.md.", r"=\s*[\w.]*\.SharedParametersFilename\b"),
    ("viewport-unchecked", "16 Views and sheets", "WARN", ALL,
     r"\bViewport\.Create\s*\(",
     "A view is placed on a sheet and the file never asks Revit whether it may be. A view that is already on "
     "a sheet stops the run with an error.",
     "Ask Viewport.CanAddViewToSheet(doc, sheetId, viewId) before each placement and report the views Revit "
     "refuses. See references/views-and-sheets.md.", r"\bCanAddViewToSheet\b"),
    ("dockable-pane-not-at-startup", "15 Docked panels", "WARN", ("cs",),
     r"\.RegisterDockablePane\s*\(",
     "A docked panel is registered outside IExternalApplication.OnStartup. Revit accepts one registration "
     "per id per session and builds its panels when it starts, so a command that registers fails the second "
     "time and the panel is missing until it is clicked.",
     "Register in OnStartup with a fixed DockablePaneId; the ribbon command only calls GetDockablePane(id).Show(). "
     "See references/docked-panels.md.", r"\bOnStartup\b"),
    ("dockable-pane-random-id", "15 Docked panels", "ERROR", ("cs",),
     r"DockablePaneId\s*\(\s*(?:new\s+Guid\s*\(\s*\)|Guid\.NewGuid\s*\()",
     "The docked panel gets a new id every time. Revit treats each as a new panel and forgets where the user "
     "put it.",
     "Write one fixed GUID in the code: new DockablePaneId(new Guid(\"...\")). See references/docked-panels.md.",
     None),
    ("dockable-pane-no-guard", "15 Docked panels", "WARN", PYREVIT,
     r"\bregister_dockable_panel\s*\(",
     "pyRevit runs startup.py again on every reload, and Revit refuses a second registration of the same "
     "panel id.",
     "Register only when forms.is_registered_dockable_panel(PanelType) is False. "
     "See references/docked-panels.md.", r"is_registered_dockable_panel|PaneIsRegistered"),
    ("ironpython-detect", "8 pyRevit", "WARN", PY,
     r"sys\.platform\s*[!=]=\s*[\"']cli[\"']|[\"']cli[\"']\s*[!=]=\s*sys\.platform",
     "sys.platform is 'cli' only in IronPython 2.7. IronPython 3 reports 'win32', so the test misses it.",
     "Test '.net' in sys.version.lower(), as pyRevit itself does. See references/tool-versions.md.",
     r"sys\.version\b"),
    ("py2-json-dumps", "8 pyRevit", "WARN", ("pyrevit",),
     r"\bjson\.dumps?\s*\(",
     "json.dumps and json.dump fail in pyRevit's default engine (IronPython 2.7.12) when the data holds an "
     "accented or non-Latin letter, such as a family, view or sheet name. The tool works on the test model "
     "and stops on the first project with such a name.",
     "Write the text with dbui.to_json(value) from the starter's lib/dbui.py (json.load and json.loads read it "
     "back), or switch the script to CPython with '#! python3'. See references/pyrevit.md.", None),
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
    ("write-in-window-event", "1 Threading", "ERROR",
     "A window's event handler (a button click) opens a Transaction itself. In a window that stays open "
     "this runs outside Revit's API context: Revit refuses it or crashes. A file with no Show() or "
     "ExternalEvent gets a WARN, because the window may be modal.",
     "Hand the work to an IExternalEventHandler and call ExternalEvent.Raise() from the click. "
     "See references/threading.md."),
    ("py2-call", "8 pyRevit", "ERROR",
     "A call or name that exists only in Python 3: super() with no arguments, print(..., end=), "
     "open(..., encoding=), os.makedirs(..., exist_ok=), FileNotFoundError and similar. The default "
     "pyRevit engine (IronPython 2.7) fails on it when that line runs.",
     "super(MyWindow, self), from __future__ import print_function, io.open(..., encoding=...), "
     "check os.path.isdir first, catch IOError / OSError; or switch the script to CPython with '#! python3'."),
    ("py2-int-division", "8 pyRevit", "WARN",
     "Two whole numbers are divided with /. In pyRevit's default engine (IronPython 2.7) that drops the "
     "fraction: 1 / 2 is 0. A percentage, an average or a progress value comes out as 0 or rounded down, "
     "and no error is shown.",
     "Write float(a) / b (or 100.0 * a / b), or put 'from __future__ import division' at the top of the "
     "script. Write // where a whole-number result is meant. See references/tool-versions.md."),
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
    ("cropbox-size", "16 Views and sheets", "WARN",
     "The size of a view on a sheet is worked out from its crop box and scale. Tags, dimensions and text keep "
     "their printed size and can lie outside the crop, so the real viewport is larger and views overlap.",
     "Place the views in a transaction that is rolled back and read Viewport.GetBoxOutline() and "
     "GetLabelOutline(). See references/views-and-sheets.md."),
    ("swallowed-error", "2 Transactions", "WARN",
     "A failed write to the model is caught and thrown away. The tool reports success and the user never "
     "learns which elements were missed.",
     "Add the element and the reason to the skipped list and show it in the result, or let the error end the "
     "run and roll back. See references/transactions.md."),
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


SWALLOWED_WRITES = WRITES + r"|\bViewport\.Create\s*\(|\bNewFamilyInstance\s*\(|\.Commit\s*\("


def swallowed_errors(bare, lang):
    """Lines of a catch-all handler with an empty body, where the try block writes to the model."""
    hits = []
    if lang == "cs":
        for start in re.finditer(r"\btry\s*\{", bare):
            depth, i = 1, start.end()
            while i < len(bare) and depth:
                depth += {"{": 1, "}": -1}.get(bare[i], 0)
                i += 1
            empty = re.match(r"\s*catch\s*(?:\(\s*(?:System\.)?Exception(?:\s+\w+)?\s*\)\s*)?\{\s*(?:continue\s*;\s*)?\}", bare[i:])
            if empty and re.search(SWALLOWED_WRITES, bare[start.end():i]):
                hits.append(bare.count("\n", 0, i + empty.group(0).index("catch")) + 1)
        return hits
    lines = bare.split("\n")
    handler = re.compile(r"(\s*)except(?:\s+(?:Exception|BaseException)(?:\s+as\s+\w+|\s*,\s*\w+)?)?\s*:\s*(pass|continue)?\s*$")
    for index, line in enumerate(lines):
        found = handler.match(line)
        if not found:
            continue
        after = [l for l in lines[index + 1:] if l.strip()]
        indent = len(found.group(1))
        if not found.group(2):
            body = []
            for l in after:
                if len(l) - len(l.lstrip()) <= indent:
                    break
                body.append(l.strip())
            if body not in (["pass"], ["continue"]):
                continue
        block = []
        for above in reversed(lines[:index]):
            if above.strip() and len(above) - len(above.lstrip()) <= indent:
                if re.match(r"\s*try\s*:", above):
                    block.append(above)
                    break
                if re.match(r"\s*except\b", above):      # an earlier handler of the same try
                    block = []
                    continue
                break
            block.append(above)
        if re.search(SWALLOWED_WRITES, "\n".join(block)):
            hits.append(index + 1)
    return hits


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


CS_TOKENS = re.compile(r'(?P<s>(?:\$@|@\$|@)"(?:[^"]|"")*"|\$?"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\')'
                       r'|(?P<c>//[^\n]*|/\*[\s\S]*?\*/)')
PY_TOKENS = re.compile(r'(?P<s>[rRbBuUfF]{0,2}(?:"""[\s\S]*?"""|\'\'\'[\s\S]*?\'\'\'|"(?:\\.|[^"\\\n])*"|'
                       r'\'(?:\\.|[^\'\\\n])*\'))|(?P<c>#[^\n]*)')


def _spaces(text):
    return re.sub(r"[^\n]", " ", text)


def split_code(text, lang):
    """Three views of the code, each the same length as `text` with line breaks kept:
    code     comments blanked; strings kept (for rules about a literal, such as a parameter name);
             triple-quoted strings (docstrings) blanked too
    bare     comments and the inside of every string blanked; quotes and prefixes kept
    comments only the comments; everything else blanked (for db-check directives)"""
    tokens = CS_TOKENS if lang == "cs" else PY_TOKENS
    code, bare, comments, last = [], [], [], 0
    for match in tokens.finditer(text):
        between = text[last:match.start()]
        code.append(between)
        bare.append(between)
        comments.append(_spaces(between))
        token = match.group(0)
        if match.group("c") is not None:
            code.append(_spaces(token))
            bare.append(_spaces(token))
            comments.append(token)
        else:
            prefix = re.match(r'[rRbBuUfF$@]*', token).group(0)
            body = token[len(prefix):]
            quote = body[:3] if body[:3] in ('"""', "'''") else body[:1]
            inner = body[len(quote):len(body) - len(quote)]
            blanked = prefix + quote + _spaces(inner) + quote
            code.append(blanked if len(quote) == 3 else token)
            bare.append(blanked)
            comments.append(_spaces(token))
        last = match.end()
    rest = text[last:]
    code.append(rest)
    bare.append(rest)
    comments.append(_spaces(rest))
    return "".join(code), "".join(bare), "".join(comments)


def clean_lines(text, lang):
    """Lines with comments blanked, so rules do not fire on commentary."""
    return split_code(text, lang)[0].split("\n")


# Python 3 only constructs, found by parsing the script with this Python's own parser.
PY3_ONLY_NAMES = {"FileNotFoundError", "FileExistsError", "PermissionError", "IsADirectoryError",
                  "NotADirectoryError", "TimeoutError", "ConnectionError", "ConnectionRefusedError",
                  "ConnectionResetError", "BrokenPipeError", "ModuleNotFoundError", "RecursionError",
                  "ProcessLookupError", "ChildProcessError", "InterruptedError", "BlockingIOError"}
PY3_ONLY_MODULES = {"pathlib", "typing", "dataclasses", "asyncio", "enum", "concurrent", "statistics", "secrets",
                    "queue", "configparser", "numpy", "pandas", "requests", "urllib.request", "urllib.parse",
                    "urllib.error", "http.client", "http.server", "html.parser", "tkinter"}


def _module_is_py3_only(name):
    return name in PY3_ONLY_MODULES or name.split(".")[0] in PY3_ONLY_MODULES


INT_CALLS = ("len", "int", "ord", "hash")
INT_OPS = (ast.Add, ast.Sub, ast.Mult, ast.FloorDiv, ast.Mod)


def _is_int(node, names):
    """True when the expression is certainly a whole number in Python 2: a whole-number literal, len(...),
    int(...), a .NET .Count, a name from `names`, or + - * // % of those."""
    if isinstance(node, ast.Constant):
        return type(node.value) is int
    if isinstance(node, ast.Name):
        return node.id in names
    if isinstance(node, ast.Call):
        return isinstance(node.func, ast.Name) and node.func.id in INT_CALLS
    if isinstance(node, ast.Attribute):
        return node.attr == "Count"
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        return _is_int(node.operand, names)
    if isinstance(node, ast.BinOp) and isinstance(node.op, INT_OPS):
        return _is_int(node.left, names) and _is_int(node.right, names)
    return False


def _target_names(target):
    return [n.id for n in ast.walk(target) if isinstance(n, ast.Name)]


def whole_number_names(tree):
    """Names that only ever hold whole numbers: a range() or enumerate() counter, or a name that is
    only assigned whole-number expressions. A name that is also an argument, or is assigned anything
    else anywhere in the file, is left out."""
    assigned = {}          # name -> list of value nodes (None: not a whole number for sure)

    def note(name, value):
        assigned.setdefault(name, []).append(value)

    for node in ast.walk(tree):
        if isinstance(node, (ast.For, ast.comprehension)):
            source, target = node.iter, node.target
            call = source.func.id if isinstance(source, ast.Call) and isinstance(source.func, ast.Name) else None
            counter = None
            if call in ("range", "xrange") and isinstance(target, ast.Name):
                counter = target
            elif call == "enumerate" and isinstance(target, ast.Tuple) and target.elts \
                    and isinstance(target.elts[0], ast.Name):
                counter = target.elts[0]
            for name in _target_names(target):
                note(name, ast.Constant(value=0) if counter is not None and name == counter.id else None)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    note(target.id, node.value)
                else:
                    for name in _target_names(target):
                        note(name, None)
        elif isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name):
            note(node.target.id, node.value if isinstance(node.op, INT_OPS) else None)
        elif isinstance(node, ast.arguments):
            for arg in node.args + node.kwonlyargs + getattr(node, "posonlyargs", []) + \
                    [a for a in (node.vararg, node.kwarg) if a is not None]:
                note(arg.arg, None)
        elif isinstance(node, (ast.With, ast.ExceptHandler, ast.Import, ast.ImportFrom, ast.Global)):
            for inner in ast.walk(node):
                if isinstance(inner, ast.withitem) and inner.optional_vars is not None:
                    for name in _target_names(inner.optional_vars):
                        note(name, None)
            if isinstance(node, ast.ExceptHandler) and node.name:
                note(node.name, None)
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                for alias in node.names:
                    note((alias.asname or alias.name).split(".")[0], None)
            if isinstance(node, ast.Global):
                for name in node.names:
                    note(name, None)
    names = set()
    while True:
        grown = {name for name, values in assigned.items()
                 if all(v is not None and _is_int(v, names) for v in values)}
        if grown == names:
            return names
        names = grown


def py3_only(text):
    """(rule, line, what) for each Python 3 only construct, or None when the code does not parse
    as Python 3 (then it is Python 2 code and the line patterns are used instead)."""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return None
    found = []
    future = {alias.name for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)
              and node.module == "__future__" for alias in node.names}
    guarded = set()       # lines inside try: ... except ImportError / NameError
    defined = set()       # names the script defines itself, e.g. FileNotFoundError = IOError
    for node in ast.walk(tree):
        if isinstance(node, ast.Try) and any(
                isinstance(h.type, (ast.Name, ast.Tuple)) and re.search(r"ImportError|NameError", ast.dump(h.type))
                for h in node.handlers if h.type is not None):
            for inner in node.body:
                guarded.update(range(inner.lineno, getattr(inner, "end_lineno", inner.lineno) + 1))
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            defined.add(node.id)

    def add(rule, node, what):
        found.append((rule, node.lineno, what))

    match_type = getattr(ast, "Match", ())
    whole = whole_number_names(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.JoinedStr):
            add("py2-fstring", node, "f\"...\"")
        elif isinstance(node, ast.AnnAssign):
            add("py2-syntax", node, "variable annotation (x: int = 0)")
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            args = node.args
            if isinstance(node, ast.AsyncFunctionDef):
                add("py2-syntax", node, "async def")
            if getattr(node, "returns", None) is not None:
                add("py2-syntax", node, "return annotation (-> type)")
            if any(a.annotation is not None for a in args.args + args.kwonlyargs + getattr(args, "posonlyargs", [])):
                add("py2-syntax", node, "argument annotation (a: int)")
            if args.kwonlyargs:
                add("py2-syntax", node, "keyword-only arguments (def f(*, a))")
            if getattr(args, "posonlyargs", []):
                add("py2-syntax", node, "positional-only arguments (def f(a, /))")
        elif isinstance(node, ast.Nonlocal):
            add("py2-syntax", node, "nonlocal")
        elif isinstance(node, (ast.Await, ast.AsyncFor, ast.AsyncWith)):
            add("py2-syntax", node, "await / async")
        elif isinstance(node, ast.NamedExpr if hasattr(ast, "NamedExpr") else ()):
            add("py2-syntax", node, "assignment expression (:=)")
        elif match_type and isinstance(node, match_type):
            add("py2-syntax", node, "match statement")
        elif isinstance(node, ast.YieldFrom):
            add("py2-syntax", node, "yield from")
        elif isinstance(node, ast.Raise) and node.cause is not None:
            add("py2-syntax", node, "raise ... from ...")
        elif isinstance(node, ast.Starred) and isinstance(node.ctx, ast.Store):
            add("py2-syntax", node, "starred assignment (a, *rest = ...)")
        elif isinstance(node, ast.Dict) and None in node.keys:
            add("py2-syntax", node, "dictionary unpacking ({**a})")
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.MatMult):
            add("py2-syntax", node, "@ operator")
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div) and "division" not in future \
                and _is_int(node.left, whole) and _is_int(node.right, whole):
            add("py2-int-division", node, "whole number / whole number")
        elif isinstance(node, (ast.Import, ast.ImportFrom)) and node.lineno not in guarded:
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
            if isinstance(node, ast.ImportFrom) and node.level:
                continue
            for name in names:
                if _module_is_py3_only(name):
                    add("py2-modules", node, "import " + name)
        elif isinstance(node, ast.Call):
            func = node.func
            words = {k.arg for k in node.keywords}
            name = func.id if isinstance(func, ast.Name) else None
            dotted = (func.value.id + "." + func.attr) if isinstance(func, ast.Attribute) and isinstance(
                func.value, ast.Name) else None
            if name == "super" and not node.args:
                add("py2-call", node, "super() with no arguments")
            elif name == "print" and words & {"end", "sep", "file", "flush"} and "print_function" not in future:
                add("py2-call", node, "print(..., %s=)" % sorted(words & {"end", "sep", "file", "flush"})[0])
            elif name == "open" and words & {"encoding", "errors", "newline"}:
                add("py2-call", node, "open(..., %s=)" % sorted(words & {"encoding", "errors", "newline"})[0])
            elif dotted == "os.makedirs" and "exist_ok" in words:
                add("py2-call", node, "os.makedirs(..., exist_ok=)")
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id in PY3_ONLY_NAMES \
                and node.id not in defined and node.lineno not in guarded:
            add("py2-call", node, node.id)
    return found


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
    return split_code(code, lang)[1]


CS_EVENT = re.compile(r"\bvoid\s+(\w+)\s*\(\s*object\s+\w+\s*,\s*[\w.]*Args\s+\w+\s*\)")
PY_EVENT = re.compile(r"^([ \t]*)def\s+\w+\s*\(\s*self\s*,\s*sender\s*,\s*\w+\s*\)\s*:", re.M)
OPENS_TXN = r"(?<![A-Za-z])(?:Sub)?Transaction(?:Group)?\s*\("


def _drop_lambda_bodies(body):
    """C#: blank the bodies of lambdas and anonymous delegates; that work runs later, elsewhere."""
    out = list(body)
    for match in re.finditer(r"(?:=>|\bdelegate\b[^{;]*?)\s*\{", body):
        depth, i = 1, match.end()
        while i < len(body) and depth:
            depth += {"{": 1, "}": -1}.get(body[i], 0)
            i += 1
        for j in range(match.end(), i - 1):
            if out[j] != "\n":
                out[j] = " "
    return "".join(out)


def window_event_writes(bare, lang):
    """Lines where a window event handler (sender, args) opens a transaction itself."""
    hits = []
    if lang == "cs":
        for match in CS_EVENT.finditer(bare):
            start = bare.find("{", match.end())
            if start < 0 or bare[match.end():start].strip():
                continue
            depth, end = 1, start + 1
            while end < len(bare) and depth:
                depth += {"{": 1, "}": -1}.get(bare[end], 0)
                end += 1
            body = _drop_lambda_bodies(bare[start:end])
            for txn in re.finditer(OPENS_TXN, body):
                hits.append(bare.count("\n", 0, start + txn.start()) + 1)
    else:
        lines = bare.split("\n")
        for match in PY_EVENT.finditer(bare):
            indent = len(match.group(1).expandtabs())
            first = bare.count("\n", 0, match.start()) + 1
            nested = None
            for number in range(first + 1, len(lines) + 1):
                line = lines[number - 1]
                if not line.strip():
                    continue
                depth = len(line) - len(line.lstrip())
                if depth <= indent:
                    break
                if nested is not None and depth > nested:
                    continue
                nested = None
                if re.match(r"\s*def\s", line):
                    nested = depth
                    continue
                if re.search(OPENS_TXN, line.split("lambda")[0]):
                    hits.append(number)
    return sorted(set(hits))


def revit_year_guarded_lines(bare):
    """C#: lines inside an #if / #elif / #else block whose condition names a Revit year or version symbol."""
    guarded, stack = set(), []
    for number, line in enumerate(bare.split("\n"), 1):
        directive = re.match(r"\s*#\s*(if|elif|else|endif)\b(.*)", line)
        if directive:
            kind, condition = directive.groups()
            if kind == "if":
                stack.append(bool(re.search(r"\d{4}|\bR\d{2}\b|REVIT", condition, re.I)))
            elif kind == "endif" and stack:
                stack.pop()
            elif kind == "elif" and stack:
                stack[-1] = stack[-1] or bool(re.search(r"\d{4}|\bR\d{2}\b|REVIT", condition, re.I))
            continue
        if any(stack):
            guarded.add(number)
    return guarded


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


def comment_text(text, lang):
    """Only the comments of the file, line count kept. db-check directives count only there,
    so a string such as "db-check: skip-file" in generated code cannot switch the check off."""
    return split_code(text, "cs" if lang in ("cs", "csproj") else "pyrevit")[2]


def apply_ignores(text, results, lang="pyrevit"):
    """Split findings into (kept, suppressed) using db-check ignore comments in the original text."""
    raw = comment_text(text, lang).split("\n")
    full = text.split("\n")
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
                    if not whole and (number == item["line"] or full[number - 1].strip().startswith(("#", "//"))):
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

    code, bare, _ = split_code(text, lang)
    lines = code.split("\n")          # comments blanked, strings kept
    bare_lines = bare.split("\n")     # comments and string contents blanked

    # Python 3 only constructs: read from the syntax tree when the script parses as Python 3.
    tree_findings = py3_only(text) if lang == "pyrevit" else None
    from_tree = {"py2-fstring", "py2-syntax", "py2-modules"} if tree_findings is not None else set()
    guarded = revit_year_guarded_lines(bare) if lang == "cs" else set()
    by_id = {r[0]: r for r in LINE_RULES}

    for rule_id, card, severity, langs, pattern, message, fix, unless in LINE_RULES:
        if lang not in langs or rule_id in from_tree:
            continue
        if unless and re.search(unless, bare):
            continue
        # Rules about a literal (a parameter name, a transaction name) read strings; all others ignore them.
        source = lines if rule_id in ("builtin-param-by-name", "unnamed-transaction", "ironpython-detect") \
            else bare_lines
        for number, line in enumerate(source, 1):
            if rule_id in ("element-id-int", "removed-api") and number in guarded:
                continue
            if re.search(pattern, line):
                results.append(finding(rule_id, card, severity, number, message, fix))

    for rule_id, number, what in tree_findings or []:
        if rule_id in FILE_RULE:
            item = file_finding(rule_id, number)
        else:
            _, card, severity, _, _, message, fix, _ = by_id[rule_id]
            item = finding(rule_id, card, severity, number, message, fix)
        item["message"] = "%s: %s" % (what, item["message"])
        results.append(item)

    if lang != "dynamo" and not re.search(r"TransactionGroup|Assimilate", bare):
        for number in transaction_in_loop(bare_lines, lang):
            results.append(file_finding("transaction-in-loop", number))

    show = r"\.Show\s*\(\s*\)" if lang == "cs" else r"\.show\s*\(\s*\)"
    # Revit's own TaskDialog is modal: dialog.Show() on one is not a modeless window.
    task_dialogs = set(re.findall(r"\b(\w+)\s*=\s*(?:new\s+)?TaskDialog\s*\(", bare))
    modeless = []
    for number, line in enumerate(bare_lines, 1):
        found = re.search(r"(\w+)?" + show, line)
        if not found or found.group(1) in task_dialogs or "TaskDialogResult" in line:
            continue
        modeless.append(number)
    if not re.search(r"ExternalEvent", bare):
        for number in modeless:
            results.append(file_finding("modeless-no-event", number))

    # A click handler that opens a transaction itself: wrong in a window that stays open,
    # whether or not the file also has an ExternalEvent somewhere.
    stays_open = modeless or re.search(r"ExternalEvent|IExternalEventHandler", bare)
    modal_only = not stays_open and re.search(r"ShowDialog\s*\(|show_dialog\s*\(", bare)
    if lang != "dynamo" and not modal_only:
        for number in window_event_writes(bare, lang):
            item = file_finding("write-in-window-event", number)
            if not stays_open:
                item["severity"] = "WARN"
            results.append(item)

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

    for number in swallowed_errors(bare, lang):
        results.append(file_finding("swallowed-error", number))
    if re.search(r"\bViewport\b", bare) and re.search(r"\.CropBox\b", bare):
        for number, line in enumerate(bare_lines, 1):
            if re.search(r"/\s*(?:float\s*\(\s*|\(\s*double\s*\)\s*)?[\w.]+\.Scale\b", line):
                results.append(file_finding("cropbox-size", number))

    if lang in PYREVIT:
        for number, line in enumerate(bare_lines, 1):
            for name in re.findall(r"(?<![\w.])forms\.([A-Za-z_]\w*)", line):
                if name not in FORMS_OK:
                    item = file_finding("unknown-forms-member", number)
                    item["message"] = "forms.%s: %s" % (name, item["message"])
                    results.append(item)

    if lang == "dynamo" and re.search(WRITES, bare) and not re.search(r"TransactionManager", bare):
        results.append(file_finding("dynamo-no-transaction"))

    if lang == "cs" and re.search(r"IExternalApplication", bare):
        startup = body_after(bare, r"\bOnStartup\s*\(")
        if re.search(r"\bFile\.(Read|Open)|HttpClient|WebClient|WebRequest|TaskDialog\.Show|\.ShowDialog\s*\(|Thread\.Sleep", startup):
            results.append(file_finding("heavy-startup"))

    if re.search(WRITES, bare) and re.search(r"\b(for|foreach|while)\b", bare) \
            and not re.search(r"IsWorkshared|GetCheckoutStatus|CheckoutElements|dbjob\.run|[Ww]orkshar\w*\s*\(", bare):
        results.append(file_finding("workshared-unchecked"))

    results, hidden = apply_ignores(text, results, lang)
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
            if re.search(r"db-check:\s*skip-file", comment_text(text, detect(path, text))):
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
