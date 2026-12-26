#!/usr/bin/env python3
# db-check: skip-file -- a Python 3 tool of this skill, not Revit code
"""The real Revit API of 2021 to 2027: look up a member, or prove every Revit call in a script.

  python db_api.py Viewport.GetLabelOutline       signatures, and the years each one exists in
  python db_api.py Viewport                       every member of a type
  python db_api.py find label outline             search by words
  python db_api.py check <file or folder>         prove the calls in .py files (pyRevit, Dynamo); names in .cs
  python db_api.py check <path> --years 2024-2026 a call missing in one of these years is an error

The names come from RevitAPI.dll and RevitAPIUI.dll of each year (revit_api.xz next to this file).
`check` follows the type of each variable from where it is made to where it is used. It reports members
that do not exist, wrong arguments, properties that cannot be read or set, and missing imports.
A call it cannot follow is counted, never guessed. It proves the call is valid, not what it does.
Standard library only. Exit code of check: 1 when there is an ERROR.
"""
import argparse
import ast
import builtins
import difflib
import functools
import io
import lzma
import re
import sys
import tokenize
import warnings
from pathlib import Path

DB = "Autodesk.Revit.DB."
UI = "Autodesk.Revit.UI."
OBJECT = "System.Object"
OBJECT_MEMBERS = {"ToString", "Equals", "GetHashCode", "GetType", "ReferenceEquals", "MemberwiseClone", "Dispose",
                  "Finalize", "Overloads"}
ENUM_MEMBERS = {"HasFlag", "CompareTo", "GetTypeCode", "value__", "GetValues", "GetNames", "GetName", "Parse",
                "TryParse", "IsDefined", "ToObject", "GetUnderlyingType", "Format"}
NUMBERS = {"System.Int32", "System.Int64", "System.Double", "System.Single", "System.Int16", "System.Byte",
           "System.UInt32", "System.UInt64", "System.UInt16", "System.Boolean", "System.Decimal"}


def base(name):
    return name.split("<", 1)[0] if name else name


def inner(name):
    """The generic arguments of a type name, split at the top level."""
    if "<" not in name:
        return []
    out, depth, start = [], 0, name.index("<") + 1
    for i in range(start, len(name)):
        if name[i] == "<":
            depth += 1
        elif name[i] == ">":
            if depth == 0:
                out.append(name[start:i])
                break
            depth -= 1
        elif name[i] == "," and depth == 0:
            out.append(name[start:i])
            start = i + 1
    return out


def short(name):
    return re.sub(r"\b(?:Autodesk\.Revit\.DB|Autodesk\.Revit\.UI|System\.Collections\.Generic|System)\.", "", name or "?")


class Member(object):
    __slots__ = ("kind", "name", "static", "type", "access", "params", "years", "old", "owner", "number")

    def __init__(self, owner, row):
        self.owner, self.kind, self.name, self.static = owner, row[0], row[1], row[2] == "s"
        self.type, self.access, self.params = row[3], "", []
        self.years, self.old = int(row[-2]), int(row[-1])
        self.number = int(float(row[4])) if self.kind == "F" and row[4] else None
        listed = row[4] if self.kind in "MC" else row[5] if self.kind == "P" else ""
        if self.kind == "P":
            self.access = row[4]
        for item in filter(None, listed.split("; ")):
            words = item.split(" ")
            how = words[0] if words[0] in ("ref", "out", "params") else ""
            self.params.append((how, " ".join(words[1:-1] if how else words[:-1]), words[-1]))

    def text(self):
        inside = ", ".join((how + " " if how else "") + short(kind) + " " + name for how, kind, name in self.params)
        if self.kind == "C":
            return "%s(%s)" % (short(self.owner), inside)
        if self.kind == "M":
            return "%s(%s) -> %s%s" % (self.name, inside, short(self.type), " [static]" if self.static else "")
        if self.kind == "P":
            how = {"r": "read only", "w": "WRITE ONLY", "rw": "read, write"}[self.access]
            return "%s%s : %s (%s)%s" % (self.name, "[%s]" % inside if inside else "", short(self.type), how,
                                         " [static]" if self.static else "")
        return "%s : %s%s" % (self.name, short(self.type), " (event)" if self.kind == "E" else "")


class Api(object):
    """The index. Types are parsed when first asked for."""

    def __init__(self, path=None):
        path = path or Path(__file__).resolve().parent / "revit_api.xz"
        text = lzma.decompress(Path(path).read_bytes()).decode("utf-8")
        head, _, rest = text.partition("\n")
        self.packages = dict(item.split("=") for item in head[1:].split())
        self.years = [int(y) for y in self.packages]
        self.all = (1 << len(self.years)) - 1
        self.blocks = {}
        for block in rest[1:].split("\n>"):
            name, _, body = block.partition("\n")
            self.blocks[name] = body
        self.parsed, self.by_short, self.children = {}, {}, {}
        self.spaces = set()
        for name, body in self.blocks.items():
            self.by_short.setdefault(name.rsplit(".", 1)[1], []).append(name)
            self.children.setdefault(body.split("\n", 1)[0].split("\t")[2], []).append(name)
            space = name.rsplit(".", 1)[0]
            while space and space not in self.blocks:
                self.spaces.add(space)
                space = space.rpartition(".")[0]
        self._below, self._names = {}, None

    def mask(self, years):
        return sum(1 << i for i, y in enumerate(self.years) if y in years)

    def show(self, mask):
        """A year mask as text: 2021-2023, 2025."""
        runs = []
        for i, year in enumerate(self.years):
            if mask >> i & 1:
                if runs and runs[-1][1] == year - 1:
                    runs[-1][1] = year
                else:
                    runs.append([year, year])
        return ", ".join(str(a) if a == b else "%d-%d" % (a, b) for a, b in runs) or "no year"

    def type(self, name):
        """(heads, {member name: [Member]}, constructors) of a type. A head is (kind, base, interfaces, years, old)."""
        name = base(name)
        if name not in self.parsed:
            heads, members, made = [], {}, []
            for line in self.blocks[name].split("\n"):
                row = line.split("\t")
                if row[0] == "T":
                    heads.append((row[1], row[2], row[3].split(";"), int(row[4]), int(row[5])))
                elif row[0]:
                    one = Member(name, row)
                    (made if row[0] == "C" else members.setdefault(one.name, [])).append(one)
            self.parsed[name] = heads, members, made
        return self.parsed[name]

    def known(self, name):
        return base(name) in self.blocks

    def kind(self, name):
        return self.type(name)[0][0][0]

    def life(self, name):
        years = old = 0
        for head in self.type(name)[0]:
            years, old = years | head[3], old | head[4]
        return years, old

    def above(self, name):
        """The type, its base types and its interfaces. None in the list stands for a type outside the index."""
        out, todo = [], [base(name)]
        while todo:
            one = todo.pop(0)
            if one in out or not one:
                continue
            if one not in self.blocks:
                if one not in (OBJECT, "System.IDisposable", "System.ValueType", "System.Enum"):
                    out.append(None)
                continue
            out.append(one)
            for head in self.type(one)[0]:
                todo += [head[1]] + head[2]
        return out

    def below(self, name):
        name = base(name)
        if name not in self._below:
            out = []
            for child in self.children.get(name, []):
                out += [child] + self.below(child)
            self._below[name] = out
        return self._below[name]

    def members(self, name, member):
        """The members with this name on the nearest type that has it. .NET hides by name, IronPython too."""
        out = []
        for one in self.above(name):
            if one:
                found = self.type(one)[1].get(member)
                if found:
                    out += found
                    if any(m.kind != "M" for m in found):
                        break
        return out

    def names(self):
        """Every member name in the Revit API."""
        if self._names is None:
            self._names = {m for t, body in self.blocks.items() if t.startswith("Autodesk.Revit.")
                           for m in re.findall(r"(?m)^[MPE]\t(\w+)", body)}
        return self._names

    def everywhere(self, member):
        return sorted(n for n, body in self.blocks.items() if "\t%s\t" % member in body and member in self.type(n)[1])


# --- following types through Python code ---------------------------------------------------------------
#
# A value is None (not known) or a tuple:
#   ("obj", type name)      an instance; collections keep their element type: "py.list<Autodesk...Wall>"
#   ("cls", type name)      the type itself, as in DB.Wall
#   ("ns", namespace)       DB, DB.Architecture
#   ("call", type, name, through)   a method; through is "obj" or "cls"
#   ("index", property members)     el.Parameter[...]
#   ("prop", type name, member)     Element.Name read from the class: has GetValue and SetValue
#   ("def", function node)  a function of this file
#   ("none",)               the value None
#   ("mod", name)           a pyRevit module

FEC = DB + "FilteredElementCollector"
ENUMERABLE = "System.Collections.Generic.IEnumerable"
PYREVIT = {
    "revit": {"doc": DB + "Document", "uidoc": UI + "UIDocument", "active_view": DB + "View",
              "active_ui_view": UI + "UIView"},
    "HOST_APP": {"doc": DB + "Document", "uidoc": UI + "UIDocument", "uiapp": UI + "UIApplication",
                 "app": "Autodesk.Revit.ApplicationServices.Application", "active_view": DB + "View"},
}
# what pyRevit's own calls give back
GIVES = {"get_selection": "py.list<%sElement>" % DB, "pick_element": DB + "Element", "pick_elements": "py.list<%sElement>" % DB,
         "pick_element_by_category": DB + "Element", "pick_elements_by_category": "py.list<%sElement>" % DB, "pick_rectangle": "py.list<%sElement>" % DB}
ALIASES = {"DB": "Autodesk.Revit.DB", "UI": "Autodesk.Revit.UI"}
# what these names hold in every Revit script; used for the arguments of a function nobody calls in the file
USUAL = {"doc": ("obj", DB + "Document"), "uidoc": ("obj", UI + "UIDocument"), "uiapp": ("obj", UI + "UIApplication")}
# categories whose instances are always of one class (a wall can be an in-place family, so walls are not here)
CLASS_OF = {"OST_Rooms": "Architecture.Room", "OST_Areas": "Area", "OST_MEPSpaces": "Mechanical.Space",
            "OST_Levels": "Level", "OST_Sheets": "ViewSheet", "OST_Doors": "FamilyInstance", "OST_Windows": "FamilyInstance"}
NO_TYPES = ("OST_Rooms", "OST_Areas", "OST_MEPSpaces", "OST_Sheets")
# names a script has to import, that are not Revit's
NEED_IMPORT = {"List": "System.Collections.Generic", "clr": "clr", "Guid": "System", "DB": "pyrevit", "UI": "pyrevit", "forms": "pyrevit",
               "revit": "pyrevit", "script": "pyrevit", "HOST_APP": "pyrevit"}
YEAR = ("year",)        # the value of HOST_APP.version and Application.VersionNumber
VERSION_WORDS = re.compile(r"version|hasattr|is_newer|is_older|is_exactly|getattr|\byear\b|revit_?year|_API\b", re.I)


class Tracer(ast.NodeVisitor):
    def __init__(self, api, tree, years, ironpython=True):
        self.api, self.tree, self.wanted, self.ironpython = api, tree, years, ironpython
        self.found, self.proved, self.lost, self.fits, self.limits = {}, set(), set(), api.all, {}
        self.env, self.scopes, self.returns, self.arguments, self.loose = {}, [], {}, {}, set()
        self.now, self.guarded, self.excused, self.renamed, self.tried, self.report = api.all, 0, 0, 0, 0, False
        self.strangers = {}
        self.free = {}
        self.stars, self.result = set(), None
        self.functions, self.chains = {}, {}
        self.shared, self.grown, self._own = set(), set(), None
        self.fields, self.seen_fields, self.seen_arguments = {}, {}, {}

    # -- results
    def say(self, node, level, text):
        if self.report:
            self.found.setdefault((node.lineno, text), (level, node.lineno, text))

    def prove(self, node):
        if self.report:
            self.proved.add((node.lineno, node.col_offset, getattr(node, "end_col_offset", 0)))

    def lose(self, node):
        if self.report:
            self.lost.add((node.lineno, node.col_offset, getattr(node, "end_col_offset", 0)))

    def lives(self, node, years, old, what):
        """Check the years a used type or member exists in."""
        if self.guarded or not self.report:
            return
        here = self.now
        self.fits &= years | (self.api.all & ~here)
        if here & ~years:
            self.limits.setdefault(what, (years, node.lineno))
        missing = self.wanted & here & ~years
        if missing:
            self.say(node, "ERROR", "%s does not exist in Revit %s. It exists in %s." % (
                what, self.api.show(missing), self.api.show(years)))
        elif old & here & self.wanted and self.api.all & ~years & ~((years & -years) - 1):
            self.say(node, "WARN", "%s is obsolete in Revit %s and exists only in %s." % (
                what, self.api.show(old), self.api.show(years)))

    # -- the run
    def run(self):
        for node in ast.walk(self.tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self.functions[node] = None
        # names that change where this reading order does not see it
        self.shared = {n for one in ast.walk(self.tree) if isinstance(one, (ast.Global, ast.Nonlocal)) for n in one.names}
        self.grown = {n.func.value.id for n in ast.walk(self.tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                      and isinstance(n.func.value, ast.Name) and n.func.attr in ("append", "extend", "insert", "add", "update")}
        self.grown |= {n.value.id for n in ast.walk(self.tree) if isinstance(n, ast.Subscript) and isinstance(n.ctx, ast.Store)
                       and isinstance(n.value, ast.Name)}
        self.grown |= {n.target.id for n in ast.walk(self.tree) if isinstance(n, ast.AugAssign) and isinstance(n.target, ast.Name)}
        # a field that is also set from outside its class, or in two classes, can hold anything
        setters = {}
        for node in ast.walk(self.tree):
            if isinstance(node, ast.ClassDef):
                for one in ast.walk(node):
                    if isinstance(one, ast.Attribute) and isinstance(one.ctx, ast.Store) \
                            and isinstance(one.value, ast.Name) and one.value.id == "self":
                        setters.setdefault(one.attr, set()).add(node)
        self.open_fields = {name for name, classes in setters.items() if len(classes) > 1}
        self.open_fields |= {n.attr for n in ast.walk(self.tree) if isinstance(n, ast.Attribute)
                             and isinstance(n.ctx, ast.Store) and not (isinstance(n.value, ast.Name) and n.value.id == "self")}
        for last in (False, False, False, True):    # each round knows what the one before learned
            self.report = last
            self.seen_fields, self.fields = self.fields, {}
            self.seen_arguments, self.arguments = self.arguments, {}
            self.env = {"__revit__": ("obj", UI + "UIApplication")}
            self.scopes, self.now, self.guarded, self.excused = [], self.api.all, 0, 0
            self.renamed = self.tried = 0
            self.body(self.tree.body)
            top = dict(self.env)
            for node in list(self.functions):
                if self.functions[node] is not None:
                    self.function(node, self.functions[node], top)
        if self.report:
            self.unimported()
        return self

    def function(self, node, outer, top):
        self.env = dict(top)
        self.env.update(outer)
        names = [a.arg for a in getattr(node.args, "posonlyargs", []) + node.args.args]
        given = self.seen_arguments.get(node, {}) if node not in self.loose else {}
        for i, name in enumerate(names):
            self.env[name] = given.get(i) or USUAL.get(name)
        for extra in node.args.kwonlyargs + [node.args.vararg, node.args.kwarg]:
            if extra is not None:
                self.env[extra.arg] = None
        self.result = []
        self.now, self.guarded, self.excused, self.renamed, self.tried = self.api.all, 0, 0, 0, 0
        cls = getattr(node, "db_class", None)
        self.me = (names[0], cls) if cls is not None and names else None
        self.body(node.body)
        self.me = None
        self.returns[node] = self.join_all(self.result) if self.result else ("none",)

    me = None

    # -- joining what two branches say about one value
    def join(self, a, b):
        if a == b:
            return a
        if a == ("none",):
            return b
        if b == ("none",):
            return a
        if a and b and a[0] == b[0] == "obj" and self.api.known(a[1]) and self.api.known(b[1]):
            shared = [t for t in self.api.above(a[1]) if t and t in self.api.above(b[1])]
            shared = [t for t in shared if self.api.kind(t) != "interface"]
            return ("obj", shared[0]) if shared else None
        return None

    def join_all(self, values):
        out = values[0]
        for value in values[1:]:
            out = self.join(out, value)
        return out

    def merge(self, one, two):
        out = {}
        for name in set(one) | set(two):
            out[name] = self.join(one[name], two[name]) if name in one and name in two else one.get(name, two.get(name))
        return out

    # -- statements
    def body(self, nodes):
        for node in nodes:
            self.visit(node)

    @staticmethod
    def leaves(nodes):
        if not nodes:
            return False
        last = nodes[-1]
        if isinstance(last, (ast.Return, ast.Raise, ast.Continue, ast.Break)):
            return True
        if not isinstance(last, ast.Expr) or not isinstance(last.value, ast.Call):
            return False
        call = last.value
        name = getattr(call.func, "attr", getattr(call.func, "id", ""))
        return name == "exit" or any(k.arg == "exitscript" and isinstance(k.value, ast.Constant) and k.value.value is True for k in call.keywords)

    def years_of(self, test):
        """The years a version test lets through, or None when it is not a version test that can be read."""
        if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
            inside = self.years_of(test.operand)
            return None if inside is None else self.api.all & ~inside
        if isinstance(test, ast.Call) and isinstance(test.func, ast.Attribute) and test.args \
                and isinstance(test.args[0], ast.Constant):
            name = test.func.attr
            try:
                year = int(test.args[0].value)
            except (TypeError, ValueError):
                return None
            same = any(isinstance(a, ast.Constant) and a.value is True
                       for a in test.args[1:] + [k.value for k in test.keywords])
            if name == "is_newer_than":
                return self.api.mask([y for y in self.api.years if y > year or same and y == year])
            if name == "is_older_than":
                return self.api.mask([y for y in self.api.years if y < year])
            if name == "is_exactly":
                return self.api.mask([year])
        if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.And):
            found = [m for m in (self.years_of(one) for one in test.values) if m is not None]
            return functools.reduce(lambda a, b: a & b, found) if found else None
        if isinstance(test, ast.Name):
            value = self.env.get(test.id)
            return value[1] if value and value[0] == "years" else None
        if isinstance(test, ast.Call) and isinstance(test.func, ast.Name):
            value = self.env.get(test.func.id)
            value = self.returns.get(value[1]) if value and value[0] == "def" else None
            return value[1] if value and value[0] == "years" else None
        if isinstance(test, ast.Compare) and len(test.ops) == 1 and self.a_year(test.left):
            turned = {ast.Gt: ast.Lt, ast.GtE: ast.LtE, ast.Lt: ast.Gt, ast.LtE: ast.GtE}.get(type(test.ops[0]), type(test.ops[0]))
            return self.years_of(ast.Compare(test.comparators[0], [turned()], [test.left]))
        if isinstance(test, ast.Compare) and len(test.ops) == 1 and self.a_year(test.comparators[0]):
            year = self.a_year(test.comparators[0])
            rule = {ast.Gt: lambda y: y > year, ast.GtE: lambda y: y >= year, ast.Lt: lambda y: y < year,
                    ast.LtE: lambda y: y <= year, ast.Eq: lambda y: y == year, ast.NotEq: lambda y: y != year}
            rule = rule.get(type(test.ops[0]))
            if rule:
                return self.api.mask([y for y in self.api.years if rule(y)])
        return None

    @staticmethod
    def a_year(node):
        """2024 or "2024" as a number, or None."""
        found = isinstance(node, ast.Constant) and re.match(r"20[1-3]\d$", str(node.value))
        return int(node.value) if found else None

    def narrow(self, test):
        """isinstance(x, DB.Wall): inside the branch x is a wall."""
        tests = test.values if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.And) else [test]
        for one in tests:
            if isinstance(one, ast.Call) and isinstance(one.func, ast.Name) and one.func.id == "isinstance" \
                    and len(one.args) == 2 and isinstance(one.args[0], ast.Name):
                kind = self.value(one.args[1])
                self.env[one.args[0].id] = ("obj", kind[1]) if kind and kind[0] == "cls" else None

    def branch(self, test, nodes, others):
        self.value(test)
        dump = ast.dump(test)
        allowed = self.years_of(test)
        unclear = allowed is None and bool(VERSION_WORDS.search(dump))
        before, now = dict(self.env), self.now
        asked = "hasattr" in dump
        self.guarded += unclear
        self.excused += asked
        self.now = now if allowed is None else now & allowed
        self.narrow(test)
        # after "isinstance(x, A)" is false, nothing more is known about x in the other branch
        self.body(nodes)
        one, self.env = self.env, dict(before)
        self.now = now if allowed is None else now & ~allowed
        self.body(others)
        two = self.env
        self.guarded -= unclear
        self.excused -= asked
        self.now = now
        gone, gone_too = self.leaves(nodes), self.leaves(others)
        self.env = two if gone and not gone_too else one if gone_too and not gone else self.merge(one, two)
        if gone and not others:
            if allowed is not None:
                self.now = now & ~allowed
            elif unclear:
                self.excused += asked
                self.guarded += 1           # the rest runs only in years this test let through
            if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
                self.narrow(test.operand)

    def visit_If(self, node):
        self.branch(node.test, node.body, node.orelse)

    def loop(self, node, bind):
        before = dict(self.env)
        report, self.report = self.report, False
        bind()
        self.body(node.body)
        self.env = self.merge(before, self.env)     # what the loop changes is known before its second round
        self.report = report
        bind()
        self.body(node.body)
        self.env = self.merge(before, self.env)
        self.body(node.orelse)

    def visit_For(self, node):
        values = self.value(node.iter)
        self.loop(node, lambda: self.bind(node.target, self.item(values)))

    def visit_While(self, node):
        self.value(node.test)
        self.loop(node, lambda: self.narrow(node.test))

    def visit_With(self, node):
        for item in node.items:
            value = self.value(item.context_expr)
            if item.optional_vars is not None:
                self.bind(item.optional_vars, value)
        self.body(node.body)

    def visit_Try(self, node):
        before = dict(self.env)
        # except AttributeError: the script expects that the member may be missing. A broad except only hides it,
        # unless it is the known way around a .Name that cannot be read.
        excused = any(h.type is not None and "'AttributeError'" in ast.dump(h.type) for h in node.handlers)
        renamed = excused or any(re.search(r"'(GetValue|__get__|name_of|ROOM_NAME|SYMBOL_NAME_PARAM|ALL_MODEL_TYPE_NAME)'", ast.dump(h)) for h in node.handlers)
        self.excused += excused
        self.renamed += renamed
        self.tried += bool(node.handlers)
        self.guarded += bool(node.handlers)         # "try the new call, except use the old one"
        self.body(node.body)
        self.body(node.orelse)
        self.excused -= excused
        self.renamed -= renamed
        self.tried -= bool(node.handlers)
        done = self.env
        for handler in node.handlers:
            self.env = self.merge(before, done)
            if handler.name:
                self.env[handler.name] = None
            self.body(handler.body)
            if not self.leaves(handler.body):
                done = self.merge(done, self.env)
        self.guarded -= bool(node.handlers)
        self.env = done
        self.body(node.finalbody)

    def visit_FunctionDef(self, node):
        for one in node.decorator_list + node.args.defaults + [d for d in node.args.kw_defaults if d]:
            self.value(one)
        self.env[node.name] = None if node.decorator_list else ("def", node)
        self.functions[node] = {} if self.result is None else dict(self.env)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node):
        for one in node.bases:
            self.value(one)
        outer, self.env = self.env, dict(self.env)
        for one in node.body:
            if isinstance(one, ast.FunctionDef):
                one.db_class = node
                self.loose.add(one)
                self.functions[one] = dict(outer) if self.result is not None else {}
            else:
                self.visit(one)
        self.env = outer
        self.env[node.name] = None

    def visit_Return(self, node):
        value = self.value(node.value) if node.value is not None else ("none",)
        if self.result is not None:
            self.result.append(value)

    def visit_Assign(self, node):
        value = self.value(node.value)
        for target in node.targets:
            self.bind(target, value, node.value)

    def visit_AnnAssign(self, node):
        if node.value is not None:
            self.bind(node.target, self.value(node.value), node.value)

    def visit_AugAssign(self, node):
        value = self.value(node.value)
        if isinstance(node.target, ast.Name):
            old = self.env.get(node.target.id)
            self.env[node.target.id] = old if old == value else None
        elif isinstance(node.target, ast.Attribute):
            owner = self.value(node.target.value)
            self.set_member(node.target, owner, value)

    def visit_Delete(self, node):
        for target in node.targets:
            if isinstance(target, ast.Name):
                self.env.pop(target.id, None)

    def visit_Global(self, node):
        for name in node.names:
            self.env[name] = None

    visit_Nonlocal = visit_Global

    def visit_Import(self, node):
        for item in node.names:
            name = item.name
            if item.asname:
                self.env[item.asname] = ("ns", name) if name in self.api.spaces else None
            else:
                top = name.split(".")[0]
                self.env[top] = ("ns", top) if name in self.api.spaces else self.env.get(top)

    def visit_ImportFrom(self, node):
        source = node.module or ""
        for item in node.names:
            name, target = item.name, item.asname or item.name
            if name == "*":
                if source in self.api.spaces:
                    for full in self.api.blocks:
                        if full.rpartition(".")[0] == source:
                            self.env[full.rpartition(".")[2]] = ("cls", full)
                    for space in self.api.spaces:
                        if space.rpartition(".")[0] == source:
                            self.env[space.rpartition(".")[2]] = ("ns", space)
                else:
                    self.stars.add(source)
            elif source in self.api.spaces:
                self.env[target] = self.inside(node, source, name)
            elif source in ("pyrevit", "pyrevit.framework") and name in ALIASES:
                self.env[target] = ("ns", ALIASES[name])
            elif source in ("pyrevit", "pyrevit.revit") and name in ("revit", "HOST_APP", "DB", "UI"):
                self.env[target] = ("ns", ALIASES[name]) if name in ALIASES else ("mod", name)
            elif source == "pyrevit.revit" and name in PYREVIT["revit"]:
                self.env[target] = ("obj", PYREVIT["revit"][name])
            elif source == "System.Collections.Generic":
                self.env[target] = ("cls", source + "." + name)
            else:
                self.env[target] = None

    def visit_Expr(self, node):
        self.value(node.value)

    def generic_visit(self, node):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.expr):
                self.value(child)
            else:
                self.visit(child)

    # -- binding names
    def bind(self, target, value, source=None):
        if isinstance(target, ast.Name):
            if target.id in self.shared:
                value = None
            elif target.id in self.grown and value and value[0] == "obj" and value[1].startswith("py."):
                value = ("obj", base(value[1]) + "<py.any>") if value[1] != "py.dict" else value
            self.env[target.id] = value
        elif isinstance(target, (ast.Tuple, ast.List)):
            parts = value[1] if value and value[0] == "tuple" else None
            for i, one in enumerate(target.elts):
                if parts is not None and len(parts) == len(target.elts) and not isinstance(one, ast.Starred):
                    self.bind(one, parts[i])
                else:
                    self.bind(one.value if isinstance(one, ast.Starred) else one,
                              self.item(value) if value and value[0] == "obj" else None)
        elif isinstance(target, ast.Attribute):
            if self.me and isinstance(target.value, ast.Name) and target.value.id == self.me[0]:
                key = (self.me[1], target.attr)
                self.fields[key] = value if key not in self.fields else self.join(self.fields[key], value)
            else:
                self.set_member(target, self.value(target.value), value)
        elif isinstance(target, ast.Subscript):
            self.value(target.value)
            self.value(target.slice)

    def item(self, value):
        """What one round of a loop over this value gives."""
        if not value or value[0] != "obj":
            return None
        kind = value[1]
        if base(kind) == FEC:
            return ("obj", (inner(kind) or [DB + "Element"])[0])
        if inner(kind) and (base(kind) in ("py.list", "py.set") or base(kind).startswith("System.Collections.Generic.")):
            if "Dictionary" in kind or "KeyValue" in kind:
                return None
            return self.instance(inner(kind)[0])
        if kind.endswith("[]"):
            return self.instance(kind[:-2])
        if self.api.known(kind):
            for one in self.api.above(kind):
                for head in self.api.type(one)[0] if one else []:
                    for face in head[2]:
                        if base(face) == ENUMERABLE:
                            return self.instance(inner(face)[0])
        return None

    @staticmethod
    def instance(kind):
        return None if not kind or kind.startswith("!") or kind in ("?", OBJECT, "py.any") else ("obj", kind)

    @staticmethod
    def listed(value, kind="py.list"):
        return ("obj", "%s<%s>" % (kind, value[1] if value and value[0] == "obj" else "py.any"))

    # -- names in the API
    def inside(self, node, space, name):
        full = space + "." + name
        if full in self.api.blocks:
            years, old = self.api.life(full)
            self.lives(node, years, old, short(full) if "." not in short(full) else full)
            self.prove(node)
            return ("cls", full)
        if full in self.api.spaces:
            return ("ns", full)
        if name.startswith("__") or space == "Autodesk":
            return None
        others = [t for t in self.api.by_short.get(name, []) if t.startswith("Autodesk.Revit.")]
        if others:
            hint = " It is %s." % " or ".join(others[:2])
        else:
            near = difflib.get_close_matches(name, [t.rsplit(".", 1)[1] for t in self.api.blocks
                                                    if t.rpartition(".")[0] == space], 2, 0.75)
            hint = " Close names: %s." % ", ".join(near) if near else ""
        self.say(node, "WARN" if self.excused else "ERROR", "%s has no type %s in any Revit year from %d to %d.%s" % (
            space, name, self.api.years[0], self.api.years[-1], hint))
        return None

    def read(self, node, kind, name, through):
        """The value of <type or instance>.<name>, with every check."""
        api = self.api
        if name == "VersionNumber" and base(kind) == "Autodesk.Revit.ApplicationServices.Application":
            self.prove(node)
            return YEAR
        if name.startswith("__") or name in OBJECT_MEMBERS:
            return None
        nested = base(kind) + "." + name
        if through == "cls" and nested in api.blocks:
            self.prove(node)
            return ("cls", nested)
        is_enum = api.kind(kind) == "enum"
        if is_enum and (name in ENUM_MEMBERS):
            return None
        found = api.members(kind, name)
        if not found and through == "obj" and api.known(kind):
            # the variable can hold a more exact type at run time: doc.GetElement(id).WallType
            lower = [t for t in api.below(kind) if name in api.type(t)[1]]
            if lower:
                values = [self.read_found(node, api.type(t)[1][name], t, name, through, False) for t in lower]
                self.lose(node)
                same = values[0] if all(v == values[0] for v in values) else None
                return same if same and same[0] == "obj" else None
        if not found and name[:4] in ("get_", "set_"):
            real = api.members(kind, name[4:]) or [m for t in api.below(kind) for m in api.type(t)[1].get(name[4:], [])]
            if real:
                self.lives_any(node, real, "%s.%s" % (short(kind), name[4:]))
                self.prove(node)
                indexed = [m for m in real if m.kind == "P" and m.params]
                return ("getter", indexed, short(kind) + "." + name) if indexed and name[0] == "g" else None
        if not found:
            if None in api.above(kind) and through == "obj" and not api.kind(kind) == "enum":
                known = {"Count", "Contains", "GetEnumerator", "Add", "Remove", "Clear", "CopyTo", "First", "Where",
                         "Select", "ToList", "Any", "All", "OfType", "Cast", "FirstOrDefault", "MoveNext", "Current",
                         "Reset", "Keys", "Values", "Item", "IndexOf", "Insert", "OrderBy", "GroupBy", "CompareTo"}
                if name in known:
                    return None
                if not base(kind).startswith("Autodesk.Revit."):
                    self.lose(node)
                    return None
            self.missing(node, kind, name)
            return None
        return self.read_found(node, found, kind, name, through, True)

    def lives_any(self, node, found, what):
        years = old = 0
        for m in found:
            years, old = years | m.years, old | m.old
        fresh = 0
        for m in found:
            fresh |= m.years & ~m.old
        self.lives(node, years, old & ~fresh, what)

    def read_found(self, node, found, kind, name, through, check):
        first = found[0]
        if check:
            self.lives_any(node, found, "%s.%s" % (short(first.owner), name))
            self.prove(node)
        if first.kind == "M":
            return ("call", base(kind), name, through)
        if first.kind == "P":
            if through == "cls" and not first.static:
                return ("prop", first.type, first)
            if first.params:
                return ("index", found)
            if check and all(m.access == "w" for m in found):
                room = name == "Name" and DB + "SpatialElement" in self.api.above(kind)
                if not self.excused and not self.renamed:
                    self.say(node, "WARN" if self.tried else "ERROR", "%s.%s cannot be read: %s declares it write only, so Python stops with "
                             "'AttributeError: %s'. Use %s." % (
                                 short(kind), name, short(first.owner), name,
                                 "get_Parameter(DB.BuiltInParameter.ROOM_NAME).AsString(); DB.Element.Name.GetValue(...) gives name and number"
                                 if room else "DB.%s.%s.GetValue(...)%s" % (
                                     self.reader(first, name), name, ", or dbcompat.name_of(...)" if name == "Name" else "")))
                return self.instance(first.type)
        if first.kind == "E":
            return None
        return self.instance(first.type)

    def reader(self, member, name):
        for one in self.api.above(member.owner)[1:]:
            if one and any("r" in m.access for m in self.api.type(one)[1].get(name, [])):
                return short(one)
        return "Element"

    def missing(self, node, kind, name):
        api = self.api
        names = {n for t in api.above(kind) if t for n in api.type(t)[1]}
        near = difflib.get_close_matches(name, sorted(names), 3, 0.72)
        hint = " Close names: %s." % ", ".join(near) if near else ""
        if api.kind(kind) != "enum":
            owners = [short(t) for t in api.everywhere(name) if t.startswith("Autodesk.Revit.")]
            if owners:
                hint += " It exists on %s%s." % (", ".join(owners[:3]), " and others" if len(owners) > 3 else "")
        what = "%s has no value %s" if api.kind(kind) == "enum" else "%s has no member %s"
        self.say(node, "WARN" if self.excused else "ERROR", (what + " in any Revit year from %d to %d.%s%s") % (
            short(kind), name, api.years[0], api.years[-1], hint, " The except around it always runs." if self.excused else ""))

    def set_member(self, node, owner, value):
        if not owner or owner[0] != "obj" or not self.api.known(owner[1]):
            if owner is None:
                self.lose(node)
            return
        kind, name = owner[1], node.attr
        found = self.api.members(kind, name)
        lower = [m for t in self.api.below(kind) for m in self.api.type(t)[1].get(name, [])]
        if not found and lower:
            self.lose(node)
            return
        if not found:
            if None not in self.api.above(kind):
                self.missing(node, kind, name)
            return
        self.lives_any(node, found, "%s.%s" % (short(found[0].owner), name))
        self.prove(node)
        if found[0].kind == "E":
            return
        if found[0].kind != "P" or not any("w" in m.access for m in found + lower):
            above = [m for t in self.api.above(kind) if t for m in self.api.type(t)[1].get(name, []) if "w" in m.access]
            if not above:
                self.say(node, "ERROR", "%s.%s is read only and cannot be set." % (short(kind), name))
        elif not self.takes(value, found[0].type):
            self.say(node, "ERROR", "%s.%s takes %s, not %s." % (short(kind), name, short(found[0].type), self.told(value)))

    # -- expressions
    def value(self, node):
        if node is None:
            return None
        method = getattr(self, "of_" + type(node).__name__, None)
        if method:
            return method(node)
        if isinstance(node, (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)):
            return self.comprehension(node)
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.expr):
                self.value(child)
        return None

    def of_Constant(self, node):
        if node.value is None:
            return ("none",)
        kinds = {bool: "System.Boolean", int: "System.Int32", float: "System.Double", str: "System.String"}
        kind = kinds.get(type(node.value))
        return ("obj", kind) if kind else None

    def of_JoinedStr(self, node):
        for child in ast.walk(node):
            if isinstance(child, ast.FormattedValue):
                self.value(child.value)
        return ("obj", "System.String")

    def of_Name(self, node):
        if node.id in self.env:
            value = self.env[node.id]
            if value and value[0] == "def" and not getattr(node, "db_called", False):
                self.loose.add(value[1])            # handed on as a value: called from somewhere else
            if value and value[0] == "cls" and self.api.known(value[1]):
                years, old = self.api.life(value[1])
                self.lives(node, years, old, short(value[1]))
                self.prove(node)
            return value
        if self.report and isinstance(node.ctx, ast.Load):
            self.free.setdefault(node.id, node)
        return None

    def of_Index(self, node):                       # Python 3.8
        return self.value(node.value)

    def of_List(self, node):
        values = [self.value(one) for one in node.elts]
        return self.listed(self.join_all(values)) if values and None not in values else self.listed(None)

    def of_Set(self, node):
        values = [self.value(one) for one in node.elts]
        return self.listed(self.join_all(values) if None not in values else None, "py.set")

    def of_Tuple(self, node):
        return ("tuple", [self.value(one) for one in node.elts])

    def of_Dict(self, node):
        for one in node.keys + node.values:
            self.value(one)
        return ("obj", "py.dict")

    def of_IfExp(self, node):
        self.value(node.test)
        dump, allowed, now = ast.dump(node.test), self.years_of(node.test), self.now
        unclear, asked = allowed is None and bool(VERSION_WORDS.search(dump)), "hasattr" in dump
        before = dict(self.env)
        self.guarded += unclear
        self.excused += asked
        self.now = now if allowed is None else now & allowed
        self.narrow(node.test)
        one = self.value(node.body)
        self.env = before
        self.now = now if allowed is None else now & ~allowed
        two = self.value(node.orelse)
        self.now = now
        self.guarded -= unclear
        self.excused -= asked
        return self.join(one, two)

    def of_BoolOp(self, node):
        before = dict(self.env)
        first = ast.dump(node.values[0])
        unclear, asked = bool(VERSION_WORDS.search(first)), "hasattr" in first
        values = [self.value(node.values[0])]
        for i, one in enumerate(node.values[1:]):
            if isinstance(node.op, ast.And):
                self.narrow(node.values[i])
            self.guarded += unclear
            self.excused += asked
            values.append(self.value(one))
            self.guarded -= unclear
            self.excused -= asked
        self.env = before
        return self.join_all(values) if isinstance(node.op, ast.Or) else None

    def of_BinOp(self, node):
        left, right = self.value(node.left), self.value(node.right)
        numbers = {"System.Int32", "System.Double", "System.Int64"}
        if left and right and left[0] == right[0] == "obj":
            if left[1] in numbers and right[1] in numbers:
                return ("obj", "System.Double") if "System.Double" in (left[1], right[1]) else \
                    None if isinstance(node.op, ast.Div) else left
            if left[1] == right[1] == DB + "XYZ" and isinstance(node.op, (ast.Add, ast.Sub)):
                return left
            if left[1] == DB + "XYZ" and right[1] in numbers and isinstance(node.op, (ast.Mult, ast.Div)):
                return left
            if left[1] == right[1] == "System.String" and isinstance(node.op, ast.Add):
                return left
        if left and left == ("obj", "System.String") and isinstance(node.op, ast.Mod):
            return left
        return None

    def of_UnaryOp(self, node):
        value = self.value(node.operand)
        return ("obj", "System.Boolean") if isinstance(node.op, ast.Not) else value

    def of_Compare(self, node):
        self.value(node.left)
        for one in node.comparators:
            self.value(one)
        years = self.years_of(node)
        if years is not None:
            return ("years", years)
        return ("obj", "System.Boolean")

    def of_NamedExpr(self, node):
        value = self.value(node.value)
        self.bind(node.target, value)
        return value

    def of_Lambda(self, node):
        before = dict(self.env)
        for one in node.args.args + node.args.kwonlyargs + [node.args.vararg, node.args.kwarg]:
            if one is not None:
                self.env[one.arg] = None
        handed = getattr(node, "db_item", None)
        if handed and len(node.args.args) == 1:
            self.env[node.args.args[0].arg] = handed
        self.value(node.body)
        self.env = before
        return None

    def comprehension(self, node):
        before = dict(self.env)
        for one in node.generators:
            self.bind(one.target, self.item(self.value(one.iter)))
            for test in one.ifs:
                self.value(test)
                self.narrow(test)
        if isinstance(node, ast.DictComp):
            self.value(node.key)
            self.value(node.value)
            out = ("obj", "py.dict")
        else:
            out = self.listed(self.value(node.elt), "py.set" if isinstance(node, ast.SetComp) else "py.list")
        self.env = before
        return out

    def of_Subscript(self, node):
        owner = self.value(node.value)
        key = self.value(node.slice)
        if owner and owner[0] == "index":
            return self.instance(owner[1][0].type)
        if owner and owner[0] == "cls" and owner[1].startswith("System.Collections.Generic."):
            kinds = key[1] if key and key[0] == "tuple" else [key]
            return ("cls", "%s<%s>" % (owner[1], ",".join(k[1] if k and k[0] == "cls" else "py.any" for k in kinds)))
        if owner and owner[0] == "tuple" and isinstance(node.slice, ast.Constant) \
                and isinstance(node.slice.value, int) and -len(owner[1]) <= node.slice.value < len(owner[1]):
            return owner[1][node.slice.value]
        if owner and owner[0] == "obj":
            if isinstance(node.slice, ast.Slice):
                return owner if owner[1].startswith("py.list") else None
            if owner[1].startswith("py.list") or "List<" in owner[1] or owner[1].endswith("[]"):
                return self.item(owner)
        return None

    def of_Attribute(self, node):
        name = node.attr = "None" if node.attr == "None_db" else node.attr
        if self.me and isinstance(node.value, ast.Name) and node.value.id == self.me[0]:
            seen = None if name in self.open_fields else self.seen_fields.get((self.me[1], name))
            return seen or USUAL.get(name)
        owner = self.value(node.value)
        if owner is None:
            if re.match(r"[A-Z][a-z]\w+$|get_[A-Z]", name):
                self.lose(node)
                if self.report and name not in self.api.names() and name not in self.api.by_short and name[4:] not in self.api.names() \
                        and name not in self.own_names():
                    self.strangers.setdefault(name, node.lineno)
            return None
        what = owner[0]
        if what == "ns":
            return self.inside(node, owner[1], name)
        if what == "mod" and owner[1] == "HOST_APP" and name in ("version", "subversion"):
            return YEAR if name == "version" else None
        if what == "mod":
            kind = PYREVIT.get(owner[1], {}).get(name)
            if owner[1] == "revit" and name in GIVES:
                return ("gives", GIVES[name])
            if owner[1] == "revit" and name in ALIASES:
                return ("ns", ALIASES[name])
            return ("obj", kind) if kind else None
        if what in ("obj", "cls") and self.api.known(owner[1]):
            if base(owner[1]) == FEC and what == "obj":
                value = self.read(node, FEC, name, what)
                return ("call", owner[1], name, "obj") if value else None
            return self.read(node, owner[1], name, what)
        if what == "prop" and name in ("GetValue", "SetValue", "__get__"):
            return ("reader", owner[1]) if name != "SetValue" else None
        if what == "obj" and owner[1].startswith("System.") and name in ("Key", "Value") and inner(owner[1]):
            return self.instance(inner(owner[1])[0 if name == "Key" else -1])
        return None

    def of_Call(self, node):
        if isinstance(node.func, ast.Name):
            node.func.db_called = True
        target = self.value(node.func)
        # key=lambda x: ... in sorted(walls) and forms: the lambda gets one item
        plain = isinstance(node.func, ast.Name) and node.func.id
        first = None
        args = []
        if plain in ("filter", "map") and len(node.args) == 2:
            second = self.value(node.args[1])
            if isinstance(node.args[0], ast.Lambda):
                node.args[0].db_item = self.item(second)
        for i, one in enumerate(node.args):
            value = self.value(one.value if isinstance(one, ast.Starred) else one)
            if i == 0:
                first = value
            args.append(value)
        for word in node.keywords:
            if isinstance(word.value, ast.Lambda) and word.arg == "key" and plain in ("sorted", "min", "max"):
                word.value.db_item = self.item(first)
            elif isinstance(word.value, ast.Lambda) and word.arg == "key" and isinstance(node.func, ast.Attribute) \
                    and node.func.attr == "sort":
                word.value.db_item = self.item(self.value(node.func.value))
        words = {k.arg: self.value(k.value) for k in node.keywords}
        starred = any(isinstance(a, ast.Starred) for a in node.args) or None in words
        if target is None:
            return self.python(plain, args, first) if plain and plain not in self.env else None
        what = target[0]
        if what == "gives":
            return ("obj", target[1])
        if what == "def":
            return self.own(target[1], args, words, starred)
        if what == "reader":
            return self.instance(target[1])
        if what == "getter":
            self.fit(node, target[1], args, words, starred, target[2])
            return self.instance(target[1][0].type)
        if what == "cls":
            return self.make(node, target[1], args, words, starred)
        if what == "call":
            return self.called(node, target, args, words, starred)
        return None

    def python(self, name, args, first):
        if name in ("list", "sorted", "reversed", "filter"):
            source = args[1] if name == "filter" and len(args) == 2 else first
            return self.listed(self.item(source))
        if name in ("set", "frozenset"):
            return self.listed(self.item(first), "py.set")
        if name == "next" or name in ("min", "max") and len(args) == 1:
            return self.item(first)
        if name == "enumerate":
            return ("obj", "py.pairs") if not self.item(first) else ("pairs", self.item(first))
        if name in ("len", "int", "float", "str") and first == YEAR:
            return YEAR
        if name in ("len", "int"):
            return ("obj", "System.Int32")
        return {"str": ("obj", "System.String"), "float": ("obj", "System.Double"), "dict": ("obj", "py.dict"),
                "round": ("obj", "System.Double"), "bool": ("obj", "System.Boolean")}.get(name)

    def own(self, node, args, words, starred):
        """A call to a function of this file: remember what it is given, return what it returns."""
        known = self.arguments.setdefault(node, {})
        if starred:
            self.loose.add(node)
        names = [a.arg for a in getattr(node.args, "posonlyargs", []) + node.args.args]
        given = dict(enumerate(args))
        for word, value in words.items():
            if word in names:
                given[names.index(word)] = value
        for i in range(len(names)):
            if i not in given:
                back = i - (len(names) - len(node.args.defaults))
                given[i] = self.value(node.args.defaults[back]) if back >= 0 else None
        for i, value in given.items():
            known[i] = value if i not in known else self.join(known[i], value)
        return self.returns.get(node)

    def make(self, node, kind, args, words, starred):
        if not self.api.known(kind):
            return ("obj", kind)
        made = self.api.type(kind)[2]
        shape = self.api.kind(kind)
        if shape in ("class", "struct") and made:
            self.fit(node, made, args, words, starred, short(kind) + "(...)")
        elif shape == "class" and not made:
            makers = sorted({m.name for ms in self.api.type(kind)[1].values() for m in ms
                             if m.kind == "M" and m.static and base(m.type) == base(kind) and not m.name.startswith("op_")})
            self.say(node, "ERROR", "%s has no public constructor.%s" % (
                short(kind), " Use %s." % ", ".join("%s.%s" % (short(kind), m) for m in makers[:4]) if makers else ""))
        if shape == "enum":
            return ("obj", kind)
        return ("obj", FEC + "<" + DB + "Element>") if kind == FEC else ("obj", kind)

    def called(self, node, target, args, words, starred):
        kind, name, through = target[1], target[2], target[3]
        found = [m for m in self.api.members(kind, name) if m.kind == "M"]
        if through == "cls" and not any(m.static for m in found):
            args = args[1:]                         # Wall.Flip(wall): the instance comes first
        self.fit(node, found, args, words, starred, "%s.%s" % (short(kind).split("<")[0], name))
        fits = self.pick(found, args, words, starred) or found
        if base(kind) == FEC and through == "obj":
            each = (inner(kind) or [DB + "Element"])[0]
            if name == "OfClass" and args and args[0] and args[0][0] == "cls":
                return ("obj", "%s<%s>" % (FEC, args[0][1]))
            if name == "OfCategory" and each == DB + "Element" and node.args and isinstance(node.args[0], ast.Attribute) \
                    and node.args[0].attr in CLASS_OF:
                category = node.args[0].attr
                sure = category in NO_TYPES or "WhereElementIsNotElementType" in self.around(node)
                return ("obj", "%s<%s>" % (FEC, DB + CLASS_OF[category])) if sure else ("obj", kind)
            if name == "WhereElementIsElementType" and each == DB + "Element":
                return ("obj", "%s<%s>" % (FEC, DB + "ElementType"))
            if name == "ToElements":
                return ("obj", "System.Collections.Generic.IList<%s>" % each)
            if name == "FirstElement":
                return ("obj", each)
            if base(fits[0].type) == FEC:
                return ("obj", kind)
        kinds = {m.type for m in fits}
        if len(kinds) != 1 or any(how in ("out", "ref") for m in fits for how, _k, _n in m.params):
            return None
        kind = kinds.pop()
        return ("none",) if kind == "System.Void" else self.instance(kind)

    def own_names(self):
        """Names this file defines or imports itself."""
        if self._own is None:
            self._own = {n.name for n in ast.walk(self.tree) if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
            self._own |= {n.attr for n in ast.walk(self.tree) if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store)}
        return self._own

    def around(self, node):
        """The other calls in the same chain: collector.OfCategory(...).WhereElementIsNotElementType()."""
        if not self.chains:
            for outer in ast.walk(self.tree):
                one, calls = outer, []
                while isinstance(one, ast.Call) and isinstance(one.func, ast.Attribute):
                    calls.append(one)
                    one = one.func.value
                for call in calls:
                    self.chains.setdefault(call, set()).update(c.func.attr for c in calls)
        return self.chains.get(node, ())

    # -- arguments
    def room(self, member):
        """(fewest, most) arguments Python can pass. out and ref can be left out: IronPython returns them."""
        most = float("inf") if any(how == "params" for how, _k, _n in member.params) else len(member.params)
        return sum(1 for how, _k, name in member.params if not how and not name.endswith("?")), most

    def pick(self, found, args, words, starred):
        if starred or words:
            return found
        out = []
        for m in found:
            low, high = self.room(m)
            if low <= len(args) <= high and self.accepts(m, args):
                out.append(m)
        return out

    def accepts(self, member, args):
        plain = [p for p in member.params if p[0] != "out"] if len(args) < len(member.params) else member.params
        for i, value in enumerate(args):
            if i >= len(plain):
                break
            how, kind, _name = plain[i]
            if how:
                break
            if not self.takes(value, kind):
                return False
        return True

    def fit(self, node, found, args, words, starred, what):
        if words and None not in words and found and self.report:
            names = {n.rstrip("?") for m in found for _h, _k, n in m.params}
            if found[0].kind == "C":
                names |= {n for t in self.api.above(found[0].owner) if t for n in self.api.type(t)[1]}
            for word in words:
                if word not in names:
                    near = difflib.get_close_matches(word, sorted(names), 2, 0.5)
                    self.say(node, "ERROR", "%s has no argument named %s.%s" % (what, word, " It has: %s." % ", ".join(near) if near else ""))
        if starred or words or not found or not self.report:
            return
        fits = self.pick(found, args, words, starred)
        if fits:
            self.prove(node)
            years = old = 0
            for m in fits:
                years, old = years | m.years, old | (m.old if len(fits) == 1 else 0)
            if not self.guarded:
                self.lives(node, years, old, "%s with %s" % (what, self.list_of(args)))
            return
        count = [m for m in found if self.room(m)[0] <= len(args) <= self.room(m)[1]]
        forms = " or ".join(sorted({"(%s)" % ", ".join(short(k) + " " + n.rstrip("?") for _h, k, n in m.params)
                                    for m in (count or found)}, key=len)[:3])
        if not count:
            self.say(node, "ERROR", "%s does not take %d argument%s. It takes %s." % (
                what, len(args), "" if len(args) == 1 else "s", forms))
            return
        hint = ""
        for m in count:
            for value, (how, kind, _n) in zip(args, m.params):
                if value and value[0] == "obj" and not self.takes(value, kind):
                    if kind == DB + "ElementId" and self.api.known(value[1]) and DB + "Element" in self.api.above(value[1]):
                        hint = " Pass its .Id."
                    elif value[1].startswith("py.list") and "ICollection<" in kind:
                        each = short(inner(kind)[0])
                        hint = " Python lists are not converted for ICollection: use List[DB.%s](items) " \
                               "(from System.Collections.Generic import List)." % each
        self.say(node, "ERROR", "%s does not take %s. It takes %s.%s" % (what, self.list_of(args), forms, hint))

    def told(self, value):
        if not value:
            return "?"
        if value == ("none",):
            return "None"
        if value[0] == "obj":
            return {"py.list": "a Python list", "py.set": "a Python set", "py.dict": "a Python dict"}.get(
                base(value[1])) or short(value[1])
        return {"cls": "the type " + short(value[1]) if len(value) > 1 else "", "tuple": "a tuple",
                "call": "the method %s without ()" % value[2] if len(value) > 2 else ""}.get(value[0], "?")

    def list_of(self, args):
        return "(%s)" % ", ".join(self.told(a) for a in args)

    def takes(self, value, kind):
        """False only when Python is sure to refuse the value. Unknown is accepted."""
        if value is None or kind.startswith("!") or kind == OBJECT or value[0] not in ("obj", "call"):
            return True
        if value[0] == "call":
            return "Func" in kind or "Action" in kind or "Handler" in kind or "Predicate" in kind or not self.api.known(kind)
        have = value[1]
        if have == kind or have == "py.any":
            return True
        a, b = base(have), base(kind)
        if a.startswith("py."):
            if self.api.known(kind) or b in NUMBERS or b == "System.String":
                return False
            if a in ("py.list", "py.set") and self.ironpython:
                if b in ("System.Collections.Generic.ICollection", "System.Collections.Generic.ISet",
                         "System.Collections.Generic.HashSet", "System.Collections.Generic.List"):
                    return False
                if a == "py.list" and b == "System.Collections.Generic.IList" and inner(have) and inner(kind):
                    each = self.instance(inner(have)[0])
                    return self.takes(each, inner(kind)[0])
            return True
        if a in NUMBERS:
            if b in NUMBERS:
                return True
            return not (b == "System.String" or self.api.known(kind) and self.api.kind(kind) != "enum")
        if a == "System.String":
            return not (b in NUMBERS or self.api.known(kind) or b == "System.Guid")
        if self.api.known(have):
            if b in NUMBERS or b == "System.String":
                return self.api.kind(have) == "enum" and b in NUMBERS
            if self.api.known(kind):
                if b in self.api.above(have) or a in self.api.above(kind):
                    return True
                return "interface" in (self.api.kind(have), self.api.kind(kind)) and self.api.kind(have) != "enum" \
                    or self.converts(have, kind)
            if b.startswith("System.Collections.") and None not in self.api.above(have) and self.item(value) is None:
                return False
        return True

    def converts(self, have, kind):
        return any(m.params[0][1] == have for t in (have, kind) for m in self.api.members(t, "op_Implicit") if m.params)

    # -- names that were never imported
    def unimported(self):
        if self.stars:
            return
        bound = {n.id for n in ast.walk(self.tree) if isinstance(n, ast.Name) and not isinstance(n.ctx, ast.Load)}
        bound |= {a.arg for n in ast.walk(self.tree) if isinstance(n, ast.arguments)
                  for a in n.args + n.kwonlyargs + [x for x in (n.vararg, n.kwarg) if x]}
        bound |= {n.name for n in ast.walk(self.tree) if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
        bound |= {(a.asname or a.name).split(".")[0] for n in ast.walk(self.tree)
                  if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
        for name, node in self.free.items():
            full = [t for t in self.api.by_short.get(name, []) if t.startswith("Autodesk.Revit.")]
            if name in NEED_IMPORT:
                full = [NEED_IMPORT[name] + "." + name if name != "clr" else name]
            if name not in bound and not hasattr(builtins, name) and full:
                self.say(node, "ERROR", "%s is used but never imported. It is %s." % (name, " or ".join(full[:2])))


STRINGS = re.compile(r"(#[^\n]*)|(?<!\w)([uUrRbB]{0,2})(\"\"\"(?:\\.|[^\\])*?\"\"\"|\'\'\'(?:\\.|[^\\])*?\'\'\'"
                     r"|\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*')", re.S)


def old_lambda(text):
    """lambda (k, v): body   ->   lambda db_p0: (lambda k, v: body)(*(list(db_p0)))"""
    skip = [m.span() for m in STRINGS.finditer(text)]

    def walk(at, stops):
        """The position of the first of these characters outside brackets and strings."""
        depth = 0
        while at < len(text):
            inside = next((end for start, end in skip if start <= at < end), None)
            if inside:
                at = inside
                continue
            if depth == 0 and text[at] in stops:
                return at
            depth += (text[at] in "([{") - (text[at] in ")]}")
            if depth < 0:
                return at
            at += 1
        return at
    found = [m for m in re.finditer(r"\blambda\s*(?=[^:\n]*\()", text) if not any(a <= m.start() < b for a, b in skip)]
    for match in reversed(found):
        colon = walk(match.end(), ":")
        given, names, parts, start = [], [], [], match.end()
        while start < colon:
            end = min(walk(start, ","), colon)
            parts.append(text[start:end].strip())
            start = end + 1
        if not any(re.match(r"\([\w\s,]+\)$", one) for one in parts):
            continue
        for n, one in enumerate(parts):
            if one.startswith("("):
                names.append("db_p%d" % n)
                given.append((one.strip("() ,"), "list(db_p%d)" % n))
            else:
                names.append(one)
                given.append((one.split("=")[0].strip(), "[%s]" % one.split("=")[0].strip()))
        end = walk(colon + 1, ",\n")
        text = "%slambda %s: (lambda %s:%s)(*(%s))%s" % (text[:match.start()], ", ".join(names), ", ".join(g[0] for g in given),
                                                        text[colon + 1:end], " + ".join(g[1] for g in given), text[end:])
        skip = [m.span() for m in STRINGS.finditer(text)]
    return text


def old_text(text):
    """Forms that are valid in Python 2 and stop Python 3 from reading the file."""
    parts, last = [], 0
    for match in list(STRINGS.finditer(text)) + [None]:
        code = text[last:match.start()] if match else text[last:]
        code = re.sub(r"(?m)^(\s*except\s+[^:\n]+?)\s*,\s*(\w+)\s*:", r"\1 as \2:", code)
        code = code.replace("<>", "!=")
        code = re.sub(r"`([^`\n]+)`", r"repr(\1)", code)
        code = re.sub(r"\b(0[xX][0-9a-fA-F]+|\d+)[lL]\b", r"\1", code)
        code = re.sub(r"(?<![\w.])0+([0-7]+)\b(?![.\w])", lambda m: "0o" + m.group(1) if m.group(1).strip("0") else "0", code)
        code = re.sub(r"(?<=\w)\.None\b", ".None_db", code)         # RevisionNumberType.None is valid in IronPython 2.7
        parts.append(code)
        if match:
            comment, prefix, body = match.groups()
            if comment is None:
                if "u" not in prefix.lower() and "r" not in prefix.lower():
                    body = re.sub(r"(\\\\)|\\(?=[UuN])|\\x(?![0-9a-fA-F]{2})", lambda m: m.group(1) or "\\\\" + m.group(0)[1:], body)
                parts.append((prefix.lower().replace("ur", "r") if len(prefix) == 2 else prefix) + body)
            else:
                parts.append(comment)
            last = match.end()
    text = "".join(parts)
    text = re.sub(r"(?m)^(\s*raise\s+[\w.]+)\s*,\s*([^\n]+)$", r"\1(\2)", text)
    text = old_lambda(text)
    return "\n".join(re.match(r"[ \t]*", line).group().expandtabs(8) + line.lstrip(" \t") for line in text.split("\n"))


def old_print(text):
    """print x  and  print >>f, x  as calls. Works on whole statements, so they may run over several lines."""
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(text).readline))
    except (tokenize.TokenError, SyntaxError, IndentationError):
        return text
    lines, edits, first = text.split("\n"), [], True
    for i, token in enumerate(tokens):
        if first and token.type == tokenize.NAME and token.string in ("print", "exec"):
            depth, end, closed = 0, None, None
            for k in range(i + 1, len(tokens)):
                other = tokens[k]
                if other.type == tokenize.OP and other.string in "([{":
                    depth += 1
                elif other.type == tokenize.OP and other.string in ")]}":
                    depth -= 1
                    if depth == 0 and closed is None:
                        closed = k
                if depth <= 0 and (other.type in (tokenize.NEWLINE, tokenize.ENDMARKER, tokenize.COMMENT) or other.string == ";"):
                    end = k
                    break
            if end is not None:
                next_one = tokens[i + 1].string
                if next_one not in ("=", ".") and not (next_one == "(" and closed == end - 1):
                    edits.append((token.end, tokens[end - 1].end if end > i + 1 else token.end, next_one == ">>"))
        if token.type in (tokenize.NEWLINE, tokenize.NL, tokenize.INDENT, tokenize.DEDENT, tokenize.COMMENT, tokenize.ENCODING) \
                or token.string in (";", ":", "else", "try", "finally"):
            first = True
        else:
            first = False
    for (row, col), (row2, col2), to_file in reversed(edits):
        if lines[row - 1][:col].endswith("exec") and row == row2:       # exec code in names
            lines[row - 1] = lines[row - 1][:col] + re.sub(r"\s+in\s+", ", ", lines[row - 1][col:col2]) + lines[row - 1][col2:]
            col2 = len(lines[row - 1]) if col2 >= len(lines[row - 1]) else col2
        lines[row2 - 1] = lines[row2 - 1][:col2] + ")" + lines[row2 - 1][col2:]
        rest = lines[row - 1][col:]
        if to_file:
            rest = re.sub(r"^\s*>>\s*([\w.]+)\s*,?", r"db_print(\1, ", rest)
            lines[row - 1] = lines[row - 1][:col - len("print")] + rest
        else:
            lines[row - 1] = lines[row - 1][:col] + "(" + rest.lstrip()
    return "\n".join(lines)


def python_3(text):
    return bool(re.match(r"#!\s*python3", text.lstrip("\ufeff \n")))


def python_tree(text):
    """The syntax tree of a script. IronPython 2.7 code gets its old forms rewritten first."""
    text = text.replace("\r\n", "\n").lstrip("\ufeff")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")             # "invalid escape sequence" is not news about a Revit tool
        return python_tree_of(text)


def python_tree_of(text):
    if python_3(text):
        return ast.parse(text)
    new_print = re.search(r"(?m)^from __future__ import [^\n]*print_function", text)
    try:
        ast.parse(text)
    except SyntaxError:
        text = old_text(text)
    return ast.parse(text if new_print else old_print(text))


def check_python(api, text, years=None):
    trace = Tracer(api, python_tree(text), api.all if years is None else years, not python_3(text))
    trace.wanted = years or 0
    trace.run()
    return trace


# --- C#: names only. The compiler does the rest. --------------------------------------------------------

def check_csharp(api, text, years=None):
    """Type.Member written in C#, for types of the namespaces the file uses. Returns findings, number proved, years."""
    import db_check
    code = db_check.split_code(text, "cs")[1]      # without comments and the inside of strings
    used = set(re.findall(r"\busing\s+(Autodesk\.[\w.]+)\s*;", code)) | {"Autodesk.Revit.DB"}
    alias = dict(re.findall(r"\busing\s+(\w+)\s*=\s*(Autodesk\.[\w.]+)\s*;", code))
    own = set(re.findall(r"\b(?:class|struct|enum|interface)\s+(\w+)", code))
    found, proved, fits, depth = {}, 0, api.all, 0
    for number, line in enumerate(code.split("\n"), 1):
        if re.match(r"\s*#if\b", line):
            depth += 1
        elif re.match(r"\s*#endif\b", line):
            depth -= 1
        for match in re.finditer(r"(?<![\w.\"])([A-Z]\w+)\.([A-Z]\w*)\b(?!\s*\.\s*\w+\s*;\s*$.^)", line):
            kind, name = match.groups()
            full = alias.get(kind)
            if full not in api.blocks:
                here = [t for t in api.by_short.get(kind, []) if t.rpartition(".")[0] in used]
                full = here[0] if len(here) == 1 else None
            if not full or kind in own or re.search(r"\b%s\s+%s\b" % (kind, kind), code):
                continue
            if full + "." + name in api.blocks or name in OBJECT_MEMBERS or api.kind(full) == "enum" and name in ENUM_MEMBERS:
                continue
            members = api.members(full, name)
            if not members:
                near = difflib.get_close_matches(name, sorted({n for t in api.above(full) if t for n in api.type(t)[1]}), 3, 0.72)
                text_ = "%s has no %s %s in any Revit year from %d to %d.%s" % (
                    short(full), "value" if api.kind(full) == "enum" else "member", name, api.years[0], api.years[-1],
                    " Close names: %s." % ", ".join(near) if near else "")
                found.setdefault((number, text_), ("ERROR", number, text_))
                continue
            proved += 1
            life = 0
            for m in members:
                life |= m.years
            if not depth:
                fits &= life
                if (years or 0) & ~life:
                    text_ = "%s.%s does not exist in Revit %s. It exists in %s." % (
                        short(full), name, api.show(years & ~life), api.show(life))
                    found.setdefault((number, text_), ("ERROR", number, text_))
    return found, proved, fits


# --- the command line ---------------------------------------------------------------------------------

def any_console():
    """A Windows console that lacks a character shows ? and does not stop the script."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")


def parse_years(api, text):
    if not text:
        return None
    out = set()
    for part in text.replace(" ", "").split(","):
        ends = [int(x) for x in part.split("-")]
        out |= set(range(ends[0], ends[-1] + 1))
    unknown = out - set(api.years)
    if unknown or not out:
        raise SystemExit("The index holds Revit %d to %d." % (api.years[0], api.years[-1]))
    return api.mask(out)


def lookup(api, name, years=None, limit=60):
    wanted = years or api.all
    name = re.sub(r"\(.*", "", name.strip())
    name = re.sub(r"^(?:DB|UI)\.", "", name)
    kinds = [name] if name in api.blocks else [t for t in api.blocks if t.endswith("." + name)]
    out = []
    if kinds:
        for kind in kinds[:4]:
            heads, members, made = api.type(kind)
            life, old = api.life(kind)
            line = " < ".join(short(t) for t in api.above(kind) if t and api.kind(t) != "interface")
            out.append("%s %s  [%s]%s" % (heads[0][0], line, api.show(life), "  obsolete in " + api.show(old) if old else ""))
            if kind.rpartition(".")[0] not in ("Autodesk.Revit.DB", "Autodesk.Revit.UI"):
                out.append("  namespace " + kind.rpartition(".")[0])
            rows = made + [m for n in sorted(members) for m in members[n] if not n.startswith("op_")]
            rows = [m for m in rows if m.years & wanted]
            for m in rows[:limit]:
                out.append("  " + (m.name if heads[0][0] == "enum" else m.text()) + years_note(api, m))
            if len(rows) > limit:
                out.append("  ... %d more. Ask for one: %s.<name>, or: find %s <word>" % (len(rows) - limit, name, name))
        return out
    if "." in name:
        owner, member = name.rsplit(".", 1)
        kinds = [owner] if owner in api.blocks else [t for t in api.blocks if t.endswith("." + owner)]
        for kind in kinds:
            real = member[4:] if member[:4] in ("get_", "set_") else member
            for m in api.members(kind, real):
                if m.years & wanted:
                    out.append("%s.%s%s" % (short(m.owner), m.text(), years_note(api, m)))
            if not out:
                for t in api.below(kind):
                    for m in api.type(t)[1].get(real, []):
                        out.append("%s.%s%s" % (short(m.owner), m.text(), years_note(api, m)))
            if not out:
                names = sorted({n for t in api.above(kind) if t for n in api.type(t)[1]})
                near = difflib.get_close_matches(member, names, 5, 0.6)
                out.append("%s has no member %s in any Revit year from %d to %d.%s" % (
                    short(kind), member, api.years[0], api.years[-1], " Close names: %s." % ", ".join(near) if near else ""))
                others = api.everywhere(member)
                if others:
                    out.append("%s exists on: %s" % (member, ", ".join(short(t) for t in others[:8])))
        if out:
            return out
    owners = api.everywhere(name)
    if owners:
        return ["%s exists on %d types:" % (name, len(owners))] + \
               ["  %s.%s%s" % (short(t), m.text(), years_note(api, m)) for t in owners[:12] for m in api.type(t)[1][name][:2]]
    return ["%s is not in the Revit API of %d to %d. Try: find <words>" % (name, api.years[0], api.years[-1])]


def years_note(api, m):
    note = "" if m.years == api.all else "  [%s]" % api.show(m.years)
    return note + ("  obsolete in " + api.show(m.old) if m.old else "")


def find(api, words, years=None, limit=40):
    words = [w.lower() for w in words]
    wanted, hits = years or api.all, []
    for kind in api.blocks:
        if all(w in kind.lower() for w in words) and api.life(kind)[0] & wanted:
            hits.append((0, len(kind), "%s %s" % (api.kind(kind), short(kind))))
        for line in api.blocks[kind].split("\n")[1:]:
            name = line.split("\t", 2)[1] if "\t" in line else ""
            full = (kind.rsplit(".", 1)[1] + "." + name).lower()
            if name and any(w in name.lower() for w in words) and all(w in full for w in words):
                m = Member(kind, line.split("\t"))
                if m.years & wanted:
                    hits.append((1, len(full), "%s.%s%s" % (short(kind), m.text(), years_note(api, m))))
    hits.sort()
    out = [h[2] for h in hits[:limit]]
    return out + (["... %d more" % (len(hits) - limit)] if len(hits) > limit else []) or ["Nothing in the Revit API has: " + " ".join(words)]


def check(api, paths, years=None):
    """Prints the findings of files and folders. Returns the number of errors."""
    import db_check
    errors, proved, lost, fits, files, limits, unread, strangers = 0, 0, 0, api.all, 0, {}, 0, []
    for path in paths:
        if not Path(path).exists():
            print("%s: ERROR not found" % path)
            errors += 1
    for path in db_check.gather([p for p in paths if Path(p).exists()]):
        if path.suffix.lower() == ".dyn":
            codes = [("%s [node %s]" % (path, i), code, "py") for i, code in db_check.dyn_scripts(path.read_text(encoding="utf-8", errors="replace"))]
        elif path.suffix.lower() in (".py", ".cs"):
            codes = [(str(path), path.read_text(encoding="utf-8", errors="replace"), path.suffix.lower()[1:])]
        else:
            continue
        for name, text, kind in codes:
            if re.search(r"db-check:\s*skip-file", text) or not re.search(db_check.REVIT_CODE, text):
                continue
            files += 1
            if kind == "cs":
                found, count, years_ok = check_csharp(api, text, years)
                proved += count
                fits &= years_ok
            else:
                try:
                    trace = check_python(api, text, years)
                except Exception as error:          # one odd file must not stop the others
                    print("%s: NOT CHECKED. It could not be read: Python 2 forms this check does not know, or a syntax fault (%s)" % (name, error))
                    errors, unread = errors + 1, unread + 1
                    continue
                strangers += ["%s (%s:%d)" % (n, Path(name.split(" [")[0]).name, line) for n, line in trace.strangers.items()]
                found, fits = trace.found, fits & trace.fits
                for what, (years_ok, line) in trace.limits.items():
                    limits.setdefault(what, (years_ok, "%s:%d" % (Path(name.split(' [')[0]).name, line)))
                proved, lost = proved + len(trace.proved), lost + len(trace.lost - trace.proved)
            lines = text.split("\n")
            for level, number, text_ in sorted(found.values(), key=lambda f: f[1]):
                near = "\n".join(lines[max(0, number - 2):number])
                if re.search(r"db-check:\s*ignore\s+api\b", near):
                    continue
                errors += level == "ERROR"
                print("%s:%d: %s %s" % (name, number, level, text_))
    print("Revit API %d-%d: %d uses proved against the real API in %d file(s), %d errors, %d uses not traced "
          "(their type is known only in Revit)." % (api.years[0], api.years[-1], proved, files, errors, lost))
    if files and not errors:
        print("Everything proved exists in Revit %s." % api.show(fits) if fits else
              "No single Revit year has every call: some are gone when others arrive. Test the version around them, or see the list.")
    if strangers:
        print("Names no Revit type has, on something this check could not follow. Fine if they are from Windows or .NET: %s%s" % (
            ", ".join(strangers[:6]), " and %d more" % (len(strangers) - 6) if len(strangers) > 6 else ""))
    for what, (years_ok, where) in sorted(limits.items(), key=lambda i: bin(i[1][0]).count("1"))[:6]:
        print("  limits the years: %s, only in %s (%s)" % (what, api.show(years_ok), where))
    return errors


def main(argv=None):
    any_console()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("words", nargs="*")
    parser.add_argument("--years", help="for example 2024 or 2023-2026")
    parser.add_argument("--limit", type=int, default=60)
    args = parser.parse_args(argv)
    if not args.words:
        parser.print_help()
        return 2
    api = Api()
    years = parse_years(api, args.years)
    if args.words[0] == "check":
        return 1 if check(api, args.words[1:], years) else 0
    if args.words[0] == "find":
        print("\n".join(find(api, args.words[1:], years, args.limit)))
        return 0
    for name in args.words:
        print("\n".join(lookup(api, name, years, args.limit)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
