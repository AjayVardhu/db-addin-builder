# Tool versions: pyRevit, Python engines, Dynamo, Visual Studio

**Status:** From docs and from source, checked 30 November 2026; pyRevit 7.2.0 added 24 December 2026. Each table names its source. Ran in Revit: 2024.3 with pyRevit 6.5.4 and IronPython 2.7.12. For any other setup, use the user's row to choose the code and give them the one-line check below.

`references/version-matrix.md` covers what changes between **Revit years**. This page covers the tools around Revit. The same script can work in one pyRevit release and fail in another, on the same Revit year.

## How to use this page

1. Find the user's row. If you do not know their versions, ask (references/ask-first.md says how the user can find them).
2. Write code that is valid in every row the tool must support. When rows differ, write for the oldest one.
3. If the user's version is not in a table, do not guess from the nearest row. Check that release's documentation or source, write for the default engine (IronPython 2.7), and give the user the one-line check below.
4. "From source" means the member or file was read in that release's source code: it exists there. Behaviour is confirmed by the check you give the user.

One-line check the user can run in any pyRevit button (works in pyRevit 4.8.16 to 7.2.0, from source):

```python
import sys
from pyrevit import HOST_APP, versionmgr
print("Revit {} | pyRevit {} | Python {}".format(
    HOST_APP.version, versionmgr.get_pyrevit_version().get_formatted(), sys.version))
```

Without code: the pyRevit tab > **About** shows the pyRevit version and the engine (read in the 6.5.5 source). The starters' helper does the same check: `dbcompat.environment()` and `dbcompat.environment_note()`.

## pyRevit release lines

Checked in the pyRevit source at the last tag of each line. Earlier releases in a line can differ.

| pyRevit | Tag checked | Revit years with a runtime in that tag | Default engine | IronPython 3 engine | CPython engine |
|---|---|---|---|---|---|
| 4.8 | 4.8.16 | 2017 to 2024 | IronPython 2.7.11 | 3.4.0 | 3.7.8 and 3.8.5 |
| 5.x | 5.3.1 | 2017 to 2026 | IronPython 2.7.12 | 3.4.2 | 3.12.3 |
| 6.x | 6.5.5 | 2017 to 2027 | IronPython 2.7.12 | 3.4.2 | 3.12.3 |
| 7.x | 7.1.0 and 7.2.0 | 2021 to 2027 | IronPython 2.7.12 | 3.4.2 | 3.12.3 |

Sources: the `pyRevitfile` at each tag (engines) and the per-year folders `dev/pyRevitLabs.PyRevit.Runtime/<year>` (Revit years). Evidence: From source. A runtime folder for a year shows that pyRevit is built for that year.

What follows from the table:

- Revit 2025 and 2026 are not in 4.8.16, and Revit 2027 is not in 5.3.1. For those years the user needs a newer line. Only the last tag of each line was read, so for an earlier release check its release notes.
- pyRevit 7 has no runtime for Revit 2020 and older. A user on such a year stays on pyRevit 6 or older.
- The default engine is IronPython 2.7 in every line. Code written for IronPython 2.7 is the safe choice everywhere.

### How the engine is chosen

| Engine | How it is chosen | Source |
|---|---|---|
| IronPython 2.7 | The default. Nothing to do. | `[engines.DEFAULT]` in `pyRevitfile`, all four tags |
| CPython 3 | First line of the script is exactly `#! python3` | `CPYTHON_HASHBANG` in `pyrevitlib/pyrevit/extensions/__init__.py`, all four tags |
| IronPython 3 | For the whole pyRevit installation, when it is attached to Revit: `pyrevit attach <clone> <engine_version> <revit_year>`. No per-script switch was found. | `UsagePatterns.txt` of the pyRevit CLI at 6.5.5. A settings screen may offer it too: look in the user's pyRevit. |

So a script cannot ask for IronPython 3. An office chooses it for everyone. Do not write IronPython 3 only code unless the user confirms the whole office runs that engine.

### Members that are the same in every tag

From source (existence only; arguments can differ, so keep to the simple calls in references/pyrevit.md):

- `HOST_APP.version`, `HOST_APP.is_newer_than()`, `HOST_APP.is_older_than()`, `HOST_APP.is_exactly()`
- `versionmgr.get_pyrevit_version().get_formatted()`, `EXEC_PARAMS.engine_ver`
- `forms.alert`, `forms.SelectFromList`, `forms.CommandSwitchWindow`, `forms.ProgressBar`, `forms.WPFWindow`, `forms.ask_for_string`, `forms.pick_file`, `forms.save_file`, `forms.select_sheets`, `forms.select_views`
- Docked panels: `forms.WPFPanel` (`panel_id`, `panel_title`, `panel_source`), `forms.register_dockable_panel`, `forms.is_registered_dockable_panel`, `forms.open_dockable_panel`, `forms.close_dockable_panel` in every tag; `forms.get_dockable_panel` and the `initial_state` / `editor_interaction` attributes from 6.5.5 (references/docked-panels.md)
- `bundle.yaml` keys `min_revit_version` and `max_revit_version`
- `with revit.Transaction(...)` never raises on a refused commit. Up to 7.1.0 the script cannot find out; 7.2.0 adds `committed` (references/transactions.md)

### Members that differ

| Topic | Older | Newer | Write this instead |
|---|---|---|---|
| Engine flags in `pyrevit.compat` | 4.8.16 has `IRONPY2711` and `IRONPY340` | 5.3.1 and later have `IRONPY`, `IRONPY2`, `IRONPY3`, `NETCORE` | `".net" in sys.version.lower()` for IronPython (the test pyRevit itself uses from 5.3.1) and `sys.version_info[0]` for 2 or 3. Both need no pyRevit import. Do not test `sys.platform`: it is `"cli"` in IronPython 2.7.12 and `"win32"` in IronPython 3.4.2 (ran in both engines outside Revit). |
| `pyrevit.forms` under CPython | 5.3.1: importing `pyrevit.forms` raises `PyRevitCPythonNotSupported` | 6.5.5 and 7.1.0: the import works, and these raise `PyRevitCPythonNotSupported` when used: `WPFWindow`, `SelectFromList`, `CommandSwitchWindow`, `ProgressBar`, `ask_for_string`, `ask_for_unique_string`, `ask_for_one_item`, `ask_for_date`, `ask_for_number_slider`, `pick_file`, `pick_folder`, `show_balloon`. Every other `forms` name, `alert` included, raises it too. 7.2.0: the main forms work in both engines (`alert`, `SelectFromList`, `WPFWindow`, `ProgressBar`, `ask_for_string`, `pick_file`, `WPFPanel` and the rest of `forms/_common.py`). | Keep every button that shows a form in IronPython, unless every user has 7.2.0 or newer. |
| Esc in `revit.pick_rectangle` | To 7.1.0: raises `OperationCanceledException` | 7.2.0: returns `None` | Catch the exception and test for `None` (references/picking.md). |
| Assistant connected to the open model | Before 7.0.0: none | 7.0.0 and later: an MCP server, beta, off by default. The agent panel and `pyrevit agent setup` are in 7.2.0 | references/live-model.md |
| Forms source layout | 4.8.16 and 5.3.1: one file, `forms/__init__.py` | 6.5.5 and 7.1.0: `forms/_ipy.py` and `forms/_cpy.py` | Nothing in a script. It matters only when you read the source to check a member. |

## Python engines: what code is valid

Each cell was run by this project's checks (`tests/engine_probe.py`, job `engines`) in the real engine, outside Revit. "No" means the engine refused the code. The same check compares this table with what the engine does on every push, so the table cannot go stale unnoticed. Run on 30 November 2026 in IronPython 2.7.12, IronPython 3.4.2, CPython 3.8.10 and CPython 3.12.10. pyRevit ships IronPython 2.7.12, IronPython 3.4.2 and CPython 3.12.3 (5.3.1 to 7.2.0); CPython 3.8 stands for the older 4.8 line.

<!-- engine-table:start -->
| Code | IronPython 2.7.12 | IronPython 3.4.2 | CPython 3.8 | CPython 3.12 |
|---|---|---|---|---|
| `"{}".format(x)` | Yes | Yes | Yes | Yes |
| f-string `f"{x}"` | No | Yes | Yes | Yes |
| Type hints on a function `def f(a: int) -> int` | No | Yes | Yes | Yes |
| Variable annotation `x: int = 1` | No | Yes | Yes | Yes |
| `nonlocal` | No | Yes | Yes | Yes |
| Keyword-only arguments `def f(*, a)` | No | Yes | Yes | Yes |
| `print "text"` without brackets | Yes | No | No | No |
| `1 / 2` gives 0.5 (not 0) | No | Yes | Yes | Yes |
| `1 / 2` gives 0.5 after `from __future__ import division` | Yes | Yes | Yes | Yes |
| `import pathlib` | No | Yes | Yes | Yes |
| `async def` | No | No | Yes | Yes |
| Walrus `(y := 2)` | No | No | Yes | Yes |
| `match` statement | No | No | No | Yes |
| `json.dumps` on accented text | No | Yes | Yes | Yes |
<!-- engine-table:end -->

Rules that follow:

- For the default engine write Python 2.7: `"{}".format(x)`, no type hints, no `pathlib`, `io.open(path, encoding="utf-8")` for text files. Write `1 / 2.0` or `float(a) / b` when you need a fraction, or put `from __future__ import division` at the top of the script: in IronPython 2.7 `1 / 2` is 0, so a percentage such as `100 * done / total` is rounded down with no error. The safety check reports it as `py2-int-division`.
- IronPython 3.4 is Python 3.4 with f-strings added (IronPython 3.4.0 release notes). It is not Python 3.12. Syntax newer than 3.4 needs a "Yes" in the table before you use it: `async def` and the walrus are refused.
- In CPython, `pyrevit.forms` is not available before pyRevit 7.2.0 (table above), and implementing .NET interfaces is less reliable (references/pyrevit.md).
- `numpy`, `pandas` and other compiled packages exist only for CPython, and only when installed for the interpreter pyRevit uses. Confirm with `import numpy` in a `#! python3` button before building on it.

## Dynamo for Revit

Which Dynamo each Revit year ships with. Source: the Dynamo Primer, "Host Integration Map", Revit table (https://primer2.dynamobim.org/a_appendix/host-integration-map). Evidence: From docs.

| Revit | Dynamo at first release | Dynamo after updates | Python engines |
|---|---|---|---|
| 2021 | 2.5 | 2.6 (2021.1) | IronPython2 only. The CPython3 engine starts in Dynamo 2.7. |
| 2022 | 2.10 | 2.12 (2022.1) | IronPython2 and CPython3 are both present. Which one a new node gets: read it in the node editor. |
| 2023 | 2.13 | 2.16 (2023.1) | CPython3. IronPython2 is no longer included; it comes from the DynamoIronPython2.7 package. |
| 2024 | 2.17 | 2.18 (2024.1), 2.19 (2024.2) | Same as 2023. |
| 2025 | 3.0 | 3.2 (2025.2), 3.3 (2025.4) | CPython3. For PythonNet3 see references/upgrade.md. |
| 2026 | 3.4 | 3.5 (2026.1), 3.6 (2026.3), 3.7 (2026.5) | Same as 2025. |
| 2027 | 4.0 | 4.1 (2027.2), 4.2 (2027.3) | PythonNet3 is the default: references/upgrade.md. |

Sources for the engines: the Dynamo team's blog says CPython3 was built in from Dynamo 2.7, and that from Dynamo 2.13 IronPython2 is removed and available as the DynamoIronPython2.7 package. A reseller's walk-through of Revit 2023 shows the package as missing until installed. The rule in references/no-install.md settles it on any machine: open the Python node, read the engine name shown there, and write for that engine.

A graph is not guaranteed to work in another Dynamo version, in either direction. Test it in every Revit year that must run it.

## C#: what must be installed to build

The C# starter is one project with a build configuration per Revit year.

| Target | Revit years | To build it you need | Source and evidence |
|---|---|---|---|
| `net48` | 2021 to 2024 | A .NET SDK. If the build says the reference assemblies for .NET Framework 4.8 are missing, install the .NET Framework 4.8 Developer Pack | Compiles: this project's checks build R21 to R24 with the .NET 10 SDK on GitHub's Windows machines |
| `net8.0-windows` | 2025, 2026 | .NET 8 SDK or newer. In Visual Studio: 2022 version 17.8 or newer | Microsoft's SDK and Visual Studio version table. Compiles: R25, R26 |
| `net10.0-windows` | 2027 | .NET 10 SDK. In Visual Studio: 2026 (version 18.0) or newer. Visual Studio 2022 cannot target `net10.0` | Microsoft's SDK and Visual Studio version table. Compiles: R27 |

Source: https://learn.microsoft.com/en-us/dotnet/core/porting/versioning-sdk-msbuild-vs

What follows:

- By Microsoft's table, Visual Studio 2022 (17.8 or newer) can build Revit 2021 to 2026, and Revit 2027 needs Visual Studio 2026. The command line needs no Visual Studio: `dotnet build -c R27` with the .NET 10 SDK.
- When a build fails on one year only, check the SDK before the code: `dotnet --list-sdks`.
- Building needs no Revit when the API comes from NuGet (`-p:RevitApiFromNuGet=true`, references/debugging.md). Running always needs that Revit year.

## Windows

| Topic | What to know | Evidence |
|---|---|---|
| `Install.cmd` of the C# starter | Needs PowerShell's full language mode. On a locked-down PC, write the `.addin` file by hand (references/debugging.md). | Ran on GitHub's Windows machines |
| Display scaling | Fixed sizes clip text at 125% and 150% scaling. Check every dialog at 150% (references/ux-patterns.md). | The user's check at 150% |
| Text files | Write UTF-8 with a byte order mark for Excel (references/data-exchange.md). In IronPython 2.7.12 `json.dumps` fails on accented text; use `dbui.to_json`. | Reproduced in IronPython 2.7.12 |

## Beyond this page

For these, work from the official documentation of that tool and version:

- pyRevit older than 4.8.16, and any release newer than 7.2.0.
- RevitPythonShell, Revit macros in Python, and other Python hosts.
- Rhino.Inside.Revit and Grasshopper.
- Packages installed into pyRevit's CPython (`numpy`, `pandas`).
- Visual Studio Code and JetBrains Rider setups for C# add-ins.
