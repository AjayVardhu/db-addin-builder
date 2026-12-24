# Card 8 - pyRevit: the engine decides what code is valid

**Status:** Ran in Revit 2024 (pyRevit 6.5.4, IronPython 2.7.12) for the calls the read starter uses: `forms.alert`, `output.print_table`, `output.linkify`, `revit.get_selection()`. Other `forms` members and other years: from docs. The `forms` members in the table below exist in the pyRevit source at 4.8.16, 5.3.1, 6.5.5, 7.1.0 and 7.2.0 (existence only). Confirm against the pyRevit version installed: references/tool-versions.md.

## Symptom

A script from an AI assistant fails on the first line with a `SyntaxError`, or with `AttributeError: 'module' object has no attribute ...` on a `forms` call, or a form works on one machine and not another.

## Why

pyRevit runs a script in one of several Python engines. The default is IronPython 2.7. CPython 3 is used only when the script asks for it. Much AI-written code silently assumes modern CPython.

## Find the engine first

- No special first line: IronPython 2.7 (default).
- First line `#! python3`: CPython 3.
- IronPython 3 is chosen for the whole pyRevit installation when it is attached to Revit, not by a script. Assume it only when the user confirms the office runs it.

Which pyRevit release ships which engine, and what code each engine accepts: references/tool-versions.md. The user can read their pyRevit version and engine in the pyRevit tab > About.

If the engine is unknown, write for IronPython 2.7 and say so.

## Wrong code AI usually writes (for the default engine)

```python
name = f"Door {mark}"                 # f-strings: not in Python 2.7
def run(doc: Document) -> None: ...   # type hints: not in Python 2.7
from pathlib import Path              # not in the 2.7 standard library
import numpy, pandas                  # not available in IronPython
forms.show_message("Done")            # invented function
forms.select_elements(...)            # invented function
percent = 100 * done / len(doors)     # whole numbers divide to a whole number in Python 2.7: 0, 0, 0 ... 100
json.dumps({"note": u"Gepr\u00fcft"})    # fails on accented text in IronPython 2.7.12: "'unknown' codec can't decode byte"
```

For the division, write `100.0 * done / len(doors)` or put `from __future__ import division` at the top of the script (the safety check reports `py2-int-division`). For the last one, write JSON with `dbui.to_json(value)` from `lib/dbui.py` (reading with `json.load` is fine), or keep the text ASCII. Reproduced in IronPython 2.7.12 outside Revit by this project's checks.

## Right pattern - IronPython 2.7

```python
# -*- coding: utf-8 -*-
from pyrevit import revit, DB, UI, forms, script

doc = revit.doc
uidoc = revit.uidoc
output = script.get_output()
logger = script.get_logger()

name = "Door {}".format(mark)
```

`pyrevit.forms` members that exist and are safe to rely on:

| Need | Use |
|---|---|
| Message, confirm, or a few choices | `forms.alert(msg, title=..., yes=True, no=True, exitscript=False)` |
| Pick from a list (single or multi) | `forms.SelectFromList.show(items, title=..., multiselect=True, name_attr="Name")` |
| One text value | `forms.ask_for_string(default=..., prompt=..., title=...)` |
| One of several commands | `forms.CommandSwitchWindow.show(options, message=...)` |
| File open / save | `forms.pick_file(file_ext="xlsx")`, `forms.save_file(file_ext="csv")`. Both return `None` when the user closes the dialog. For what goes in the file: references/data-exchange.md |
| Pick in the model | `revit.pick_element(message)`, `revit.pick_elements(message)`. Both return `None` on Esc: references/picking.md |
| Pick sheets / views | `forms.select_sheets()`, `forms.select_views()` |
| Progress | `forms.ProgressBar(...)` - see references/progress-cancel.md |
| Custom window from XAML | subclass `forms.WPFWindow(xaml_file)`; `show_dialog()` opens it modal. Start from `--kind window` (references/ux-patterns.md), not from an empty file |
| Docked panel (like Properties) | subclass `forms.WPFPanel`, register it in the extension's `startup.py` with `forms.register_dockable_panel` behind `forms.is_registered_dockable_panel`, open it with `forms.open_dockable_panel(id)`. Start from `assets/pyrevit/panel_startup.py` (references/docked-panels.md) |

Anything outside this table: check it exists in the installed pyRevit before using it, and tell the user it needs checking.

Use the user's selection through `revit.get_selection()`; `.element_ids` and `.elements` give what is selected.

Results go to the output window as a table with clickable ids:

```python
output.print_table(
    table_data=[[output.linkify(el.Id), reason] for el, reason in skipped],
    columns=["Element", "Why skipped"],
    title="Skipped doors")
```

## CPython engine: know the limits before choosing it

Choose `#! python3` only when a CPython-only library is the point of the tool. Costs to state up front:

- Implementing .NET interfaces (such as `IExternalEventHandler` or `IFailuresPreprocessor`) and WPF event binding are less reliable than in IronPython.
- `pyrevit.forms` is not available before pyRevit 7.2.0: in 5.3.1 the import fails, and in 6.5.5 and 7.1.0 every `forms` call raises `PyRevitCPythonNotSupported`. From 7.2.0 the main forms are there in CPython too (from source). For an office with mixed versions, a CPython button shows no pyRevit form.
- Some other `pyrevit` helper modules behave differently or are unavailable.
- Extra packages must be installed for the interpreter pyRevit uses, on every user's machine.

A common split: keep the Revit-facing button in IronPython, and move heavy data work to a separate CPython step that exchanges files.

## One script, many Revit years

A pyRevit script is not rebuilt per year, so it must branch at run time where the API differs. Use `HOST_APP.is_newer_than(2023)` from `pyrevit`, inside one helper in `lib/`. `HOST_APP.version` is text such as `"2024"`: wrap it in `int(...)` before comparing, because comparing it with a number is silently wrong in IronPython 2.7. The branch points are listed in references/version-matrix.md.

## Bundle layout

```
MyTools.extension/
  MyTools.tab/
    QA.panel/
      Door Audit.pushbutton/
        script.py
        icon.png          (and icon.dark.png for the dark theme)
        bundle.yaml       (title, tooltip, author, min_revit_version, max_revit_version)
  lib/                    (shared modules, importable from every script)
```

Changing a label means editing `title` in `bundle.yaml`, not renaming logic. Put shared code in `lib/`, not copied into each button.

## Verify (2 minutes)

1. Reload pyRevit and click the button in the target Revit year. It runs with no error in the output window.
2. Search the script for `f"`, `f'`, `->`, `pathlib`, `nonlocal`: none present when the engine is IronPython 2.7.
3. Every `forms.` call is in the table above or was confirmed in the installed pyRevit.
