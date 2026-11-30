# -*- coding: utf-8 -*-
# db-check: skip-file -- a probe of the Python engine, not a Revit tool
"""Which Python code does this engine accept?

  <engine> tests/engine_probe.py        (IronPython 2.7, IronPython 3.4, CPython 3)

Runs small pieces of code and prints yes or no for each. The table in
references/tool-versions.md is filled from these lines. Run outside Revit: it shows what the engine
accepts, and nothing about pyRevit or Revit.
"""
import sys

ACCENT = b"Gepr\xc3\xbcft".decode("utf-8")

PROBES = [
    ("`\"{}\".format(x)`", 'assert "{}".format(1) == "1"'),
    ("f-string `f\"{x}\"`", 'x = 1\nassert f"{x}" == "1"'),
    ("Type hints on a function `def f(a: int) -> int`", "def f(a: int) -> int:\n    return a\nassert f(1) == 1"),
    ("Variable annotation `x: int = 1`", "x: int = 1"),
    ("`nonlocal`", "def f():\n    a = 1\n    def g():\n        nonlocal a\n        a = 2\n    g()\n    return a\nassert f() == 2"),
    ("Keyword-only arguments `def f(*, a)`", "def f(*, a):\n    return a\nassert f(a=1) == 1"),
    ("`print \"text\"` without brackets", 'print ""'),
    ("`1 / 2` gives 0.5 (not 0)", "assert 1 / 2 == 0.5"),
    ("`import pathlib`", "import pathlib"),
    ("`async def`", "async def f():\n    pass"),
    ("Walrus `(y := 2)`", "assert (y := 2) == 2"),
    ("`match` statement", "match 1:\n    case 1:\n        pass"),
    ("`json.dumps` on accented text", "import json\nassert json.loads(json.dumps({'v': ACCENT}))['v'] == ACCENT"),
]


def accepts(code):
    try:
        exec(compile(code, "<probe>", "exec"), {"ACCENT": ACCENT})
        return True
    except Exception:      # SyntaxError included
        return False


iron = ".net" in sys.version.lower() or "ironpython" in sys.version.lower()
engine = "{} {}.{}.{}".format("IronPython" if iron else "CPython", *sys.version_info[:3])
results = dict((label, accepts(code)) for label, code in PROBES)
print("ENGINE: " + engine)
for label, _code in PROBES:
    print("PROBE | {} | {}".format(label, "Yes" if results[label] else "No"))


def expect(label_start, wanted):
    for label in results:
        if label.startswith(label_start):
            assert results[label] is wanted, "{}: {} should be {}".format(engine, label, wanted)
            return
    raise AssertionError("no probe starts with " + label_start)


# Only what a source states is asserted. Everything else is recorded as found.
expect("`\"{}\".format", True)
if sys.version_info[0] == 2:
    for start in ("f-string", "Type hints", "Variable annotation", "`nonlocal`", "`import pathlib`", "`1 / 2`"):
        expect(start, False)
    expect("`print", True)
else:
    for start in ("f-string", "Type hints", "`nonlocal`", "`1 / 2`"):      # IronPython 3.4.0 release notes: f-strings
        expect(start, True)
    expect("`print", False)
if not iron and sys.version_info >= (3, 8):
    for start in ("Variable annotation", "`import pathlib`", "`async def`", "Walrus", "`json.dumps`"):
        expect(start, True)
    expect("`match`", sys.version_info >= (3, 10))
if iron and sys.version_info[0] == 2:
    expect("`json.dumps`", False)
print("engine probe OK")
