#!/usr/bin/env python3
# db-check: skip-file -- a Python 3 tool of this skill, not Revit code
"""A stand-in for Revit and pyRevit, used by db_rehearse.py. Not a tool of its own.

Every type and member comes from the real API of the chosen year (db_api.py): a member that does not exist,
a wrong argument or a property that cannot be read fails here as it does in Revit. What the common members DO
is written below by hand. A member with no behaviour here raises NotRehearsed: the run stops and says so.
It never makes up an answer.
"""
import _thread
import ast
import builtins
import copy
import functools
import importlib
import importlib.abc
import importlib.util
import io
import itertools
import math
import os
import re
import string
import sys
import tempfile
import threading
import types
import uuid
import warnings
import xml.etree.ElementTree as xml

import db_api
import db_check

DB, UI = "Autodesk.Revit.DB.", "Autodesk.Revit.UI."
world = None            # the World of the run in progress


class NotRehearsed(BaseException):
    """The script needs something the stand-in does not have. BaseException: no `except Exception` hides it, and
    the world remembers the first one, so that a bare `except:` does not hide it either."""

    def __init__(self, text):
        BaseException.__init__(self, text)
        if world is not None and world.stop is None:
            world.stop = self


class World(object):
    """One run: the model, what the user answers, and everything that happened."""

    def __init__(self, api, year, name="", workshared=False, refuse=False, fail_at=0, cancel_at=0, empty=False,
                 select=False, answers=None, file=None, params=None, view=None):
        self.api, self.year, self.name = api, year, name
        self.bit = api.mask([year])
        self.workshared, self.refuse, self.fail_at, self.cancel_at = workshared, refuse, fail_at, cancel_at
        self.empty, self.answers, self.file, self.params = empty, answers or {}, file, params or {}
        self.elements, self.last_id = {}, 1000
        self.open, self.undo, self.commits, self.refused = [], [], 0, 0
        self.asks, self.cancelled, self.cancel_mark, self.cancel_soft = [], False, None, False
        self.told, self.writes, self.warnings, self.warning_dialogs = [], 0, [], 0
        self.foreign, self.touched, self.notes, self.soft, self.shared = set(), {}, [], set(), {}
        self.selection, self.selected, self.controls, self.traps = [], [], [], {}
        self.types, self.enums = {}, {}
        self.checker = db_api.Tracer(api, ast.parse(""), 0)
        self.checker.report = True
        self.refused_set = None
        self.stop, self.ignored, self.late, self.repeats = None, [], False, 0
        self.staying, self.events, self.outside, self.persistent = [], [], False, True
        self.want_selection, self.view = select, view

    def note(self, text):
        if text not in self.notes:
            self.notes.append(text)

    def tell(self, kind, text):
        text = re.sub(r"\*?Running in Revit \d+ \| .*?send this line with it\.\*?", "", str(text))     # dbcompat: true, but not of Revit
        text = " ".join(text.split())
        if text:
            self.told.append((kind, text, self.commits + self.refused))

    def ask(self, label, soft=False):
        """The user meets a dialog. True: this user backs out of it. soft: 'No' is also a normal answer.
        The same question a fourth time: the user is done and leaves, as in "pick doors, Esc to finish"."""
        label = " ".join(str(label).split())[:70]
        if self.asks.count(label) >= 3:
            self.repeats += 1
            if self.repeats > 200:
                raise NotRehearsed("an end to the question '%s': the user cannot leave it" % label)
            return True
        self.asks.append(label)
        if len(self.asks) == self.cancel_at:
            self.cancelled, self.cancel_mark, self.cancel_soft = True, self.commits, soft
            return True
        return False

    def answer(self, *labels):
        for label in labels:
            for key, value in self.answers.items():
                if label and key.lower() in str(label).lower():
                    return value
        return None

    # -- the model as plain values, to compare before and after
    def state(self):
        out = {}
        for number, el in self.elements.items():
            values = {k: "" if v is None else str(v) for k, v in el._d.items() if k in SEEN or k == "point"}
            values.update({v[3]: "" if v[1] is None else str(v[1]) for v in el._p.values()})
            out[number] = (el.db_label(), values)
        return out

    def snapshot(self):
        return dict(self.elements), {n: (dict(e._d), {k: list(v) for k, v in e._p.items()}) for n, e in self.elements.items()}, \
            list(self.warnings), set(self.foreign)

    def restore(self, saved):
        elements, values, self.warnings, self.foreign = saved
        for number, el in self.elements.items():
            if number not in elements:
                object.__setattr__(el, "_dead", True)
        self.elements = dict(elements)
        for number, el in elements.items():
            object.__setattr__(el, "_dead", False)
            object.__setattr__(el, "_d", dict(values[number][0]))
            object.__setattr__(el, "_p", {k: list(v) for k, v in values[number][1].items()})

    def touch(self, el, what):
        if not any(t._d["level"] == "Transaction" for t in self.open):
            raise net("Exceptions.ModificationOutsideTransactionException", "Attempt to modify the model outside of transaction.")
        self.writes += 1
        if self.fail_at and self.writes == self.fail_at:
            raise net("Exceptions.InvalidOperationException", "Revit refused this change (made up by the rehearsal).")
        if el is None:
            return
        number = el._d["id"]
        self.touched.setdefault(number, what)
        if number in self.traps and self.traps[number][0] in ("owned", "stale"):
            self.foreign.add(number)


SEEN = {"name", "SheetNumber", "Number", "Scale", "Pinned", "ViewTemplateId", "type_id", "GroupId", "SheetId", "CropBoxActive"}


# --- types made from the index -------------------------------------------------------------------------

DOES, SETS = {}, {}


def does(*names):
    """The behaviour of a method, the value of a property, or Type() for a constructor."""
    def keep(function):
        for name in names:
            DOES[full(name)] = function
        return function
    return keep


def sets(*names):
    def keep(function):
        for name in names:
            SETS[full(name)] = function
        return function
    return keep


def full(name):
    if name.startswith("Autodesk."):
        return name
    if name.startswith("Exceptions.") or name.startswith("ApplicationServices.") or name.startswith("Creation."):
        return "Autodesk.Revit." + name
    return UI + name[3:] if name.startswith("UI.") else DB + name


def behaviour(table, kind, name):
    for one in world.api.above(kind):
        if one and one + "." + name in table:
            return table[one + "." + name]
    return None


def static_value(value):
    """A run-time value as db_api describes it, so the same argument check is used."""
    if value is None:
        return ("none",)
    if isinstance(value, Enum):
        return ("obj", value._type)
    if isinstance(value, NetType) and "_full" in value.__dict__:
        return ("cls", value._full)
    if isinstance(value, NetObject):
        return ("obj", type(value)._full)
    if isinstance(value, NetException):
        return None
    if isinstance(value, bool):
        return ("obj", "System.Boolean")
    for kind, name in ((int, "System.Int32"), (float, "System.Double"), (str, "System.String")):
        if isinstance(value, kind):
            return ("obj", name)
    if isinstance(value, NetList):
        return ("obj", "System.Collections.Generic.List<%s>" % value._of)
    if isinstance(value, (list, set)):
        each = next((static_value(v) for v in value), None)
        return ("obj", "py.%s<%s>" % ("list" if isinstance(value, list) else "set",
                                      each[1] if each and each[0] == "obj" else "py.any"))
    if isinstance(value, dict):
        return ("obj", "py.dict")
    return None


def check_arguments(found, args, what):
    now = [m for m in found if m.years & world.bit]
    values = [static_value(a) for a in args]
    if now and not world.checker.pick(now, values, {}, False):
        world.checker.found.clear()
        spot = types.SimpleNamespace(lineno=0, col_offset=0)
        world.checker.fit(spot, now, values, {}, False, what)
        texts = [t for _l, _n, t in world.checker.found.values()]
        raise TypeError(texts[0] if texts else "%s does not take these arguments" % what)


class Enum(object):
    def __init__(self, kind, name, number):
        self._type, self._name, self._number = kind, name, number

    def __eq__(self, other):
        return isinstance(other, Enum) and other._type == self._type and other._name == self._name

    def __ne__(self, other):
        return not self == other

    def __hash__(self):
        return hash((self._type, self._name))

    def __str__(self):
        return self._name

    __repr__ = ToString = __str__

    def __format__(self, spec):
        return format(self._name, spec)

    value__ = property(lambda self: self._number)

    def __or__(self, other):
        return Enum(self._type, self._name + ", " + other._name, self._number | other._number)

    def HasFlag(self, other):
        return other._name in self._name.split(", ")

    def __int__(self):
        return self._number

    def __lt__(self, other):
        return self._number < other._number


class NetType(type):
    """The class of every Revit type: static members, enum values, nested types."""

    def __getattr__(cls, name):
        if name.startswith("__") or "_full" not in dir(cls):
            raise AttributeError(name)
        kind = cls._full
        api = world.api
        if kind + "." + name in api.blocks:
            return revit_type(kind + "." + name)
        found = [m for m in api.members(kind, name) if m.years & world.bit]
        if not found:
            raise AttributeError("type object '%s' has no attribute '%s'" % (kind.rsplit(".", 1)[1], name))
        if api.kind(kind) == "enum":
            return enum_value(kind, name)
        first = found[0]
        if first.kind == "M":
            return Method(kind, name, found, None, cls)
        if not first.static:
            return ClassProperty(kind, name)
        function = behaviour(DOES, kind, name)
        if function:
            return function()
        if first.type == DB + "ForgeTypeId":
            return revit_type(DB + "ForgeTypeId")("%s.%s" % (db_api.short(kind), name))
        raise NotRehearsed("%s.%s" % (db_api.short(kind), name))

    def __instancecheck__(cls, one):
        if isinstance(one, Enum):
            return cls.__dict__.get("_full") == one._type
        return type.__instancecheck__(cls, one)

    def __call__(cls, *args, **words):
        if "_full" not in cls.__dict__:                         # a class written in the script
            return type.__call__(cls, *args, **words)
        kind, api = cls._full, world.api
        shape = api.kind(kind)
        if shape == "enum":
            if len(args) == 1 and isinstance(args[0], int):
                for name in enum_names(kind):
                    if enum_value(kind, name)._number == args[0]:
                        return enum_value(kind, name)
            raise NotRehearsed("%s(number)" % db_api.short(kind))
        made = api.type(kind)[2]
        if shape == "class" and not [m for m in made if m.years & world.bit]:
            raise TypeError("Cannot create instances of %s: it has no public constructor" % db_api.short(kind))
        if made and not words:
            check_arguments(made, args, db_api.short(kind) + "(...)")
        one = type.__call__(cls)
        function = behaviour(DOES, kind, "()")
        if function:
            function(one, *args)
        else:
            one._d["arguments"] = args
        for name, value in words.items():
            setattr(one, name, value)
        return one


def enum_names(kind):
    return sorted(n for n, ms in world.api.type(kind)[1].items() if ms[0].kind == "F" and ms[0].static and ms[0].years & world.bit)


def enum_value(kind, name):
    """The value with its real number, read from the API of the year."""
    if (kind, name) not in world.enums:
        found = [m for m in world.api.type(kind)[1].get(name, []) if m.years & world.bit] or world.api.type(kind)[1][name]
        world.enums[(kind, name)] = Enum(kind, name, found[0].number)
    return world.enums[(kind, name)]


class ClassProperty(object):
    """DB.Element.Name, read from the class: GetValue works where .Name cannot be read."""

    def __init__(self, kind, name):
        self.kind, self.name = kind, name

    def GetValue(self, one):
        if not isinstance(one, NetObject):
            raise TypeError("%s.%s.GetValue takes an element, not %s" % (db_api.short(self.kind), self.name, world.checker.told(static_value(one))))
        return value_of(one, self.kind, self.name)

    def SetValue(self, one, value):
        setattr(one, self.name, value)

    def __get__(self, one, owner=None):         # DB.Element.Name.__get__(wall_type), an old idiom
        return self.GetValue(one)


class Method(object):
    def __init__(self, kind, name, found, one, cls=None):
        self.kind, self.name, self.found, self.one, self.cls = kind, name, found, one, cls

    def __call__(self, *args, **words):
        what = "%s.%s" % (db_api.short(self.kind), self.name)
        one, found = self.one, self.found
        if one is None and not any(m.static for m in found):
            one, args = args[0], args[1:]                       # Wall.Flip(wall)
        if words:
            args = by_name(found, args, words)
        check_arguments(found, args, what)
        function = behaviour(DOES, self.kind, self.name)
        if function is None:
            raise NotRehearsed("%s(%s)" % (what, ", ".join(world.checker.told(static_value(a)) for a in args)))
        return function(*args) if one is None or all(m.static for m in found) else function(one, *args)


def by_name(found, args, words):
    for m in found:
        names = [p[2].rstrip("?") for p in m.params]
        if set(words) <= set(names[len(args):]) and len(args) + len(words) == len(names):
            return tuple(args) + tuple(words[n] for n in names[len(args):])
    raise TypeError("%s() got an unexpected keyword argument" % found[0].name)


def value_of(one, kind, name):
    function = behaviour(DOES, type(one)._full if isinstance(one, NetObject) else kind, name)
    if function:
        return function(one)
    if name in one._d:
        return one._d[name]
    if name == "Name" and "name" in one._d:
        return one._d["name"]
    raise NotRehearsed("%s.%s" % (db_api.short(kind), name))


class NetObject(object, metaclass=NetType):
    def __init__(self, *args, **words):
        object.__setattr__(self, "_d", {})
        object.__setattr__(self, "_p", {})
        object.__setattr__(self, "_dead", False)

    def __new__(cls, *args, **words):
        one = object.__new__(cls)
        NetObject.__init__(one)                 # a script's own class does not have to call the base
        return one

    def __getattr__(self, name):
        if name.startswith("__") or name in ("_d", "_p", "_dead"):
            raise AttributeError(name)
        cls = type(self)
        api = world.api
        kind = cls._full
        if self._dead and name != "IsValidObject":
            raise net("Exceptions.InvalidObjectException", "The referenced object is not valid, possibly because it has been "
                      "deleted from the database, or its creation was undone.")
        if name in ("GetType", "Dispose"):
            return lambda: cls if name == "GetType" else None
        if name == "ToString":
            return lambda: str(self)
        if name in ("Equals", "GetHashCode"):
            return (lambda other: self == other) if name == "Equals" else (lambda: hash(self))
        found = [m for m in api.members(kind, name) if m.years & world.bit]
        if not found and name[:4] in ("get_", "set_"):
            real = [m for m in api.members(kind, name[4:]) if m.kind == "P" and m.years & world.bit]
            if real:
                function = behaviour(DOES, kind, name)

                def indexed(*args):
                    check_arguments([m for m in real if m.params] or real, args, "%s.%s" % (db_api.short(kind), name))
                    if function is None:
                        raise NotRehearsed("%s.%s" % (db_api.short(kind), name))
                    return function(self, *args)
                return indexed
        if not found:
            raise AttributeError("'%s' object has no attribute '%s'" % (kind.rsplit(".", 1)[1], name))
        first = found[0]
        if first.kind == "M":
            return Method(kind, name, found, self)
        if first.kind == "E":
            return Event()
        if first.kind == "P" and first.params:
            function = behaviour(DOES, kind, "get_" + name)
            if function is None:
                raise NotRehearsed("%s.%s[...]" % (db_api.short(kind), name))
            return Indexer(functools.partial(function, self))
        if first.kind == "P" and all(m.access == "w" for m in found):
            raise AttributeError(name)
        return value_of(self, kind, name)

    def __setattr__(self, name, value):
        cls = type(self)
        if name in self.__dict__ or name.startswith("_"):
            return object.__setattr__(self, name, value)
        kind = cls._full
        found = [m for m in world.api.members(kind, name) if m.years & world.bit]
        if "_full" not in cls.__dict__ and not found:
            return object.__setattr__(self, name, value)
        if not found:
            raise AttributeError("'%s' object has no attribute '%s'" % (kind.rsplit(".", 1)[1], name))
        if found[0].kind == "E":
            return None
        writable = [m for t in world.api.above(kind) if t for m in world.api.type(t)[1].get(name, []) if "w" in m.access]
        if not writable:
            raise AttributeError("attribute '%s' of '%s' object is read-only" % (name, kind.rsplit(".", 1)[1]))
        if not world.checker.takes(static_value(value), writable[0].type):
            raise TypeError("expected %s, got %s" % (db_api.short(writable[0].type), world.checker.told(static_value(value))))
        function = behaviour(SETS, kind, name)
        if function:
            return function(self, value)
        if isinstance(self, revit_type(DB + "Element")):
            world.touch(self, name)
            if name not in self._d and name != "Name":
                raise NotRehearsed("%s.%s = ..." % (db_api.short(kind), name))
        self._d["name" if name == "Name" else name] = value

    def __eq__(self, other):
        if not isinstance(other, NetObject):
            return False
        if "id" in self._d and "id" in other._d:
            return self._d["id"] == other._d["id"] and type(self) is type(other)
        if "number" in self._d and "number" in other._d:
            return self._d["number"] == other._d["number"]
        if "TypeId" in self._d and "TypeId" in other._d:
            return self._d["TypeId"] == other._d["TypeId"]
        return self is other

    def __ne__(self, other):
        return not self == other

    def __hash__(self):
        for key in ("id", "number", "TypeId"):
            if key in self._d:
                return hash((key, self._d[key]))
        return id(self)

    def __str__(self):
        return str(self._d["number"]) if "number" in self._d else type(self)._full if hasattr(type(self), "_full") else "object"

    __repr__ = __str__

    def __iter__(self):
        function = behaviour(DOES, type(self)._full, "iter")
        if function is None:
            raise TypeError("'%s' object is not iterable" % type(self)._full.rsplit(".", 1)[1])
        return iter(function(self))

    def __getitem__(self, key):
        function = behaviour(DOES, type(self)._full, "[]")
        if function is None:
            raise NotRehearsed("%s[...]" % db_api.short(type(self)._full))
        return function(self, key)

    def __enter__(self):
        return self

    def __exit__(self, *_error):
        if self._d.get("status") == "Started":      # Dispose() of a started transaction rolls it back
            self.RollBack()

    def _math(self, other, name):
        function = behaviour(DOES, type(self)._full, name)
        if function is None or other is None:
            raise TypeError("unsupported operand type(s) for %s: '%s'" % (name, db_api.short(type(self)._full)))
        return function(self, other)

    __add__ = lambda self, other: self._math(other, "+")
    __sub__ = lambda self, other: self._math(other, "-")
    __mul__ = __rmul__ = lambda self, other: self._math(other, "*")
    __truediv__ = lambda self, other: self._math(other, "/")
    __neg__ = lambda self: self._math(-1.0, "*")
    __lt__ = lambda self, other: self._math(other, "<")

    def db_label(self):
        d = self._d
        short = type(self)._full.rsplit(".", 1)[1]
        name = d.get("SheetNumber") or d.get("Number") or d.get("name") or ""
        return "%s '%s' [%s]" % (d.get("label", short), name, d["id"])


class NetException(Exception):
    @property
    def Message(self):
        return str(self)


class Indexer(object):
    def __init__(self, function):
        self.function = function

    def __getitem__(self, key):
        return self.function(key)


def revit_type(kind):
    kind = db_api.base(kind)
    if kind in world.types:
        return world.types[kind]
    api = world.api
    if not api.life(kind)[0] & world.bit:
        raise AttributeError("'%s' does not exist in Revit %d (only in %s)" % (kind, world.year, api.show(api.life(kind)[0])))
    parent = next(head[1] for head in api.type(kind)[0] if head[3] & world.bit)
    if kind.startswith("Autodesk.Revit.Exceptions.") and kind != "Autodesk.Revit.Exceptions.FunctionId":
        base = revit_type(parent) if parent in api.blocks else NetException
        made = type(kind.rsplit(".", 1)[1], (base,), {"_full": kind})
    else:
        base = revit_type(parent) if parent in api.blocks else NetObject
        made = NetType(kind.rsplit(".", 1)[1], (base,), {"_full": kind, "__doc__": kind})
    world.types[kind] = made
    return made


def net(name, *args):
    return revit_type(full(name))(*args)


def bare(name, /, **values):
    """An object the script can hold but not make itself."""
    one = type.__call__(revit_type(full(name)))
    one._d.update(values)
    return one


class NetList(list):
    _of = "py.any"

    def __init__(self, items=()):
        list.__init__(self, () if isinstance(items, int) else items)

    Count = property(list.__len__)
    Add = Append = list.append
    AddRange = list.extend
    Clear = list.clear
    Insert = list.insert
    IndexOf = lambda self, one: list.index(self, one) if one in self else -1
    Contains = list.__contains__
    ToArray = ToList = lambda self: self

    def Remove(self, one):
        if one in self:
            list.remove(self, one)
            return True
        return False


class NetSet(NetList):
    def __init__(self, items=()):
        NetList.__init__(self)
        for one in items:
            self.Add(one)

    def Add(self, one):
        if one not in self:
            list.append(self, one)
            return True
        return False


class Generic(object):
    """List[DB.ElementId]"""

    def __init__(self, kind):
        self.kind = kind

    def __getitem__(self, of):
        name = getattr(of, "_full", None) if isinstance(of, NetType) else {
            str: "System.String", int: "System.Int32", float: "System.Double"}.get(of, "py.any")
        return type(self.kind.__name__, (self.kind,), {"_of": name or "py.any"})


def listed(items, of="py.any"):
    out = NetList(items)
    out._of = of
    return out


# --- numbers, units, geometry --------------------------------------------------------------------------

@does("ElementId.()")
def _(self, value=None):
    self._d["number"] = int(value)


@does("ElementId.Value", "ElementId.IntegerValue")
def _(self):
    return self._d["number"]


@does("ElementId.InvalidElementId")
def _():
    return eid(-1)


@does("ElementId.Compare", "ElementId.CompareTo")
def _(self, other):
    return (self._d["number"] > other._d["number"]) - (self._d["number"] < other._d["number"])


DOES[full("ElementId.<")] = lambda a, b: a._d["number"] < b._d["number"]


def eid(number):
    return bare("ElementId", number=int(number))


@does("ForgeTypeId.()")
def _(self, text=""):
    self._d["TypeId"] = text


@does("ForgeTypeId.Empty")
def _(self):
    return not self._d["TypeId"]


UNITS = {"Millimeters": (304.8, 0, " mm"), "Centimeters": (30.48, 1, " cm"), "Meters": (0.3048, 3, " m"), "Feet": (1.0, 3, ""),
         "FeetFractionalInches": (1.0, 3, "'"), "Inches": (12.0, 2, "\""), "SquareMeters": (0.09290304, 2, " m\u00b2"),
         "SquareFeet": (1.0, 2, " SF"), "CubicMeters": (0.028316846592, 2, " m\u00b3"), "Degrees": (180 / math.pi, 2, "\u00b0")}
SPEC_UNITS = {"SpecTypeId.Length": "Millimeters", "SpecTypeId.Area": "SquareMeters", "SpecTypeId.Volume": "CubicMeters",
              "SpecTypeId.Angle": "Degrees"}


def factor(unit):
    name = unit._d["TypeId"].rsplit(".", 1)[-1]
    if name not in UNITS:
        raise NotRehearsed("the unit " + unit._d["TypeId"])
    return UNITS[name]


def unit_of(spec):
    if spec._d["TypeId"] not in SPEC_UNITS:
        raise NotRehearsed("the format of " + spec._d["TypeId"])
    return bare("ForgeTypeId", TypeId="UnitTypeId." + SPEC_UNITS[spec._d["TypeId"]])


does("UnitUtils.ConvertToInternalUnits")(lambda value, unit: value / factor(unit)[0])
does("UnitUtils.ConvertFromInternalUnits")(lambda value, unit: value * factor(unit)[0])
does("Document.GetUnits")(lambda self: bare("Units"))
does("LabelUtils.GetLabelForUnit")(lambda unit, *_language: re.sub(r"(?<=.)([A-Z])", r" \1", unit._d["TypeId"].rsplit(".", 1)[-1]).capitalize())
does("Units.GetFormatOptions")(lambda self, spec: bare("FormatOptions", unit=unit_of(spec), Accuracy=1.0))
does("FormatOptions.GetUnitTypeId")(lambda self: self._d["unit"])


@does("UnitFormatUtils.Format")
def _(units, spec, value, *_more):
    size, digits, end = factor(unit_of(spec))
    return "%.*f%s" % (digits, value * size, end)


@does("UnitFormatUtils.TryParse")
def _(units, spec, text, *more):
    size, _digits, end = factor(unit_of(spec))
    found = re.match(r"^\s*(-?\d+(?:[.,]\d+)?)\s*(\w*)\s*$", text or "")
    good = bool(found) and found.group(2) in ("", end.strip())
    value = float(found.group(1).replace(",", ".")) / size if good else 0.0
    if more and hasattr(more[0], "Value"):
        more[0].Value = value
        return good
    return good, value


def xyz(x=0.0, y=0.0, z=0.0):
    return bare("XYZ", X=float(x), Y=float(y), Z=float(z))


def three(p):
    return p._d["X"], p._d["Y"], p._d["Z"]


@does("XYZ.()")
def _(self, x=0.0, y=0.0, z=0.0):
    self._d.update(X=float(x), Y=float(y), Z=float(z))


@does("UV.()")
def _(self, u=0.0, v=0.0):
    self._d.update(U=float(u), V=float(v))


does("XYZ.Zero")(lambda: xyz())
does("XYZ.BasisX")(lambda: xyz(1))
does("XYZ.BasisY")(lambda: xyz(0, 1))
does("XYZ.BasisZ")(lambda: xyz(0, 0, 1))
does("XYZ.+", "XYZ.Add")(lambda a, b: xyz(*[i + j for i, j in zip(three(a), three(b))]))
does("XYZ.-", "XYZ.Subtract")(lambda a, b: xyz(*[i - j for i, j in zip(three(a), three(b))]))
does("XYZ.*", "XYZ.Multiply")(lambda a, n: xyz(*[i * n for i in three(a)]))
does("XYZ./", "XYZ.Divide")(lambda a, n: xyz(*[i / n for i in three(a)]))
does("XYZ.Negate")(lambda a: xyz(*[-i for i in three(a)]))
does("XYZ.GetLength")(lambda a: math.sqrt(sum(i * i for i in three(a))))
does("XYZ.DistanceTo")(lambda a, b: math.dist(three(a), three(b)))
does("XYZ.DotProduct")(lambda a, b: sum(i * j for i, j in zip(three(a), three(b))))
does("XYZ.IsAlmostEqualTo")(lambda a, b, near=1e-9: math.dist(three(a), three(b)) < near)
does("XYZ.CrossProduct")(lambda a, b: xyz(*[three(a)[i - 2] * three(b)[i - 1] - three(a)[i - 1] * three(b)[i - 2] for i in range(3)]))
does("XYZ.IsZeroLength")(lambda a: math.dist(three(a), (0, 0, 0)) < 1e-9)


@does("XYZ.Normalize")
def _(a):
    size = math.sqrt(sum(i * i for i in three(a)))
    return xyz(*[i / size for i in three(a)]) if size > 1e-9 else xyz()


@does("Line.CreateBound")
def _(a, b):
    if math.dist(three(a), three(b)) < 0.00256:
        raise net("Exceptions.ArgumentsInconsistentException", "Curve length is too small for Revit's tolerance (as identified by "
                  "Application.ShortCurveTolerance).")
    return bare("Line", ends=(a, b), IsBound=True)


does("Curve.GetEndPoint")(lambda self, i: self._d["ends"][i])
does("Curve.Length", "Curve.ApproximateLength")(lambda self: math.dist(*map(three, self._d["ends"])))
does("Line.Direction")(lambda self: DOES[full("XYZ.Normalize")](DOES[full("XYZ.-")](self._d["ends"][1], self._d["ends"][0])))
does("Line.Origin")(lambda self: self._d["ends"][0])


@does("Curve.Evaluate")
def _(self, at, normalized):
    a, b = map(three, self._d["ends"])
    part = at if normalized else at / math.dist(a, b)
    return xyz(*[i + (j - i) * part for i, j in zip(a, b)])


@does("CurveLoop.Create")
def _(curves):
    ends = [c._d["ends"] for c in curves]
    if any(math.dist(three(a[1]), three(b[0])) > 1e-6 for a, b in zip(ends, ends[1:])):
        raise net("Exceptions.ArgumentException", "The input curves are not contiguous.")
    return bare("CurveLoop", curves=list(curves))


does("CurveLoop.iter")(lambda self: self._d["curves"])
does("CurveLoop.NumberOfCurves")(lambda self: len(self._d["curves"]))


@does("Outline.()")
def _(self, low, high):
    self._d.update(MinimumPoint=low, MaximumPoint=high)


# --- elements ------------------------------------------------------------------------------------------

# parameter -> (name in English, storage, a field of the element it is the same as)
PARAMETERS = {
    "ALL_MODEL_MARK": ("Mark", "String", None), "ALL_MODEL_INSTANCE_COMMENTS": ("Comments", "String", None),
    "ALL_MODEL_TYPE_MARK": ("Type Mark", "String", None), "ALL_MODEL_TYPE_COMMENTS": ("Type Comments", "String", None),
    "SYMBOL_NAME_PARAM": ("Type Name", "String", "name"), "ALL_MODEL_TYPE_NAME": ("Type Name", "String", "name"),
    "ALL_MODEL_FAMILY_NAME": ("Family Name", "String", "FamilyName"),
    "DOOR_FIRE_RATING": ("Fire Rating", "String", None), "FAMILY_LEVEL_PARAM": ("Level", "ElementId", "LevelId"),
    "INSTANCE_SILL_HEIGHT_PARAM": ("Sill Height", "Double", None),
    "ROOM_NAME": ("Name", "String", "name"), "ROOM_NUMBER": ("Number", "String", "Number"), "ROOM_AREA": ("Area", "Double", "Area"),
    "ROOM_DEPARTMENT": ("Department", "String", None), "ROOM_LEVEL_ID": ("Level", "ElementId", "LevelId"),
    "WALL_USER_HEIGHT_PARAM": ("Unconnected Height", "Double", None), "WALL_BASE_OFFSET": ("Base Offset", "Double", None),
    "WALL_BASE_CONSTRAINT": ("Base Constraint", "ElementId", "LevelId"), "CURVE_ELEM_LENGTH": ("Length", "Double", "length"),
    "SHEET_NUMBER": ("Sheet Number", "String", "SheetNumber"), "SHEET_NAME": ("Sheet Name", "String", "name"),
    "SHEET_DRAWN_BY": ("Drawn By", "String", None), "SHEET_CHECKED_BY": ("Checked By", "String", None),
    "SHEET_APPROVED_BY": ("Approved By", "String", None), "SHEET_ISSUE_DATE": ("Sheet Issue Date", "String", None),
    "VIEW_NAME": ("View Name", "String", "name"), "VIEW_SCALE": ("Scale Value    1:", "Integer", "Scale"),
    "VIEW_DESCRIPTION": ("Title on Sheet", "String", None), "DATUM_TEXT": ("Name", "String", "name"),
    "LEVEL_ELEV": ("Elevation", "Double", "Elevation"), "ELEM_TYPE_PARAM": ("Type", "ElementId", "type_id"),
}
READ_ONLY = {"ROOM_AREA", "CURVE_ELEM_LENGTH", "ALL_MODEL_FAMILY_NAME", "ROOM_LEVEL_ID"}
MEASURES = {"ROOM_AREA": "SpecTypeId.Area", "INSTANCE_SILL_HEIGHT_PARAM": "SpecTypeId.Length",
            "WALL_USER_HEIGHT_PARAM": "SpecTypeId.Length", "WALL_BASE_OFFSET": "SpecTypeId.Length",
            "CURVE_ELEM_LENGTH": "SpecTypeId.Length", "LEVEL_ELEV": "SpecTypeId.Length"}
COMMON = ("ALL_MODEL_INSTANCE_COMMENTS",)
FIELDS = {"Doors": ("ALL_MODEL_MARK", "FAMILY_LEVEL_PARAM", "INSTANCE_SILL_HEIGHT_PARAM", "ELEM_TYPE_PARAM"),
          "Windows": ("ALL_MODEL_MARK", "FAMILY_LEVEL_PARAM", "INSTANCE_SILL_HEIGHT_PARAM", "ELEM_TYPE_PARAM"),
          "Walls": ("ALL_MODEL_MARK", "WALL_USER_HEIGHT_PARAM", "WALL_BASE_OFFSET", "WALL_BASE_CONSTRAINT", "CURVE_ELEM_LENGTH",
                    "ELEM_TYPE_PARAM"),
          "Rooms": ("ROOM_NAME", "ROOM_NUMBER", "ROOM_AREA", "ROOM_DEPARTMENT", "ROOM_LEVEL_ID"),
          "Sheets": ("SHEET_NUMBER", "SHEET_NAME", "SHEET_DRAWN_BY", "SHEET_CHECKED_BY", "SHEET_APPROVED_BY", "SHEET_ISSUE_DATE"),
          "Views": ("VIEW_NAME", "VIEW_SCALE", "VIEW_DESCRIPTION"), "Levels": ("DATUM_TEXT", "LEVEL_ELEV"), "Grids": ("DATUM_TEXT",),
          "types": ("ALL_MODEL_TYPE_MARK", "ALL_MODEL_TYPE_COMMENTS", "SYMBOL_NAME_PARAM", "ALL_MODEL_TYPE_NAME",
                    "ALL_MODEL_FAMILY_NAME", "DOOR_FIRE_RATING")}


def add(kind, name, category=None, number=None, is_type=False, params=None, **values):
    """Put an element into the model."""
    one = bare(kind)
    if number is None:
        world.last_id += 7
        number = world.last_id
    one._d.update(id=number, name=name, category=category, is_type=is_type, Pinned=False, GroupId=eid(-1), LevelId=eid(-1),
                  DesignOption=None, CreatedPhaseId=eid(-1), DemolishedPhaseId=eid(-1), type_id=eid(-1), OwnerViewId=eid(-1),
                  AssemblyInstanceId=eid(-1), UniqueId="%s-%08x" % (uuid.UUID(int=number), number))
    one._d.update(values)
    params = params or {}
    for key in (FIELDS["types"] if is_type else COMMON + FIELDS.get(category, ())):
        label, storage, field = PARAMETERS[key]
        one._p[key] = [storage, params.get(key), key in READ_ONLY, label, field]
    if not is_type and category and kind not in ("Phase", "Workset"):
        for label, value in world.params.items():
            one._p["user:" + label] = ["String", value, False, label, None]
    world.elements[number] = one
    return one


does("Element.Id")(lambda self: eid(self._d["id"]))
does("Element.Document")(lambda self: world.doc)
does("Element.GetTypeId")(lambda self: self._d["type_id"])
does("Element.IsValidObject", "Document.IsValidObject")(lambda self: not self._dead)
does("Element.HasPhases")(lambda self: self._d["category"] in ("Doors", "Windows", "Walls", "Rooms") and not self._d["is_type"])
does("Element.Name")(lambda self: "%s %s" % (self._d["name"], self._d["Number"]) if self._d["category"] == "Rooms" else self._d["name"])
does("Element.WorksetId")(lambda self: bare("WorksetId", IntegerValue=1, number=1))
does("Element.CanHaveTypeAssigned")(lambda self: self._d["type_id"]._d["number"] > 0)


@does("Element.Category")
def _(self):
    return category(self._d["category"])


def category(name):
    if not name:
        return None
    enum = enum_value(DB + "BuiltInCategory", "OST_" + name)
    return bare("Category", name=name, Id=eid(int(enum)), BuiltInCategory=enum, CategoryType=enum_value(
        DB + "CategoryType", "Annotation" if name in ("Sheets", "Views", "Levels", "Grids", "TextNotes") else "Model"), Parent=None)


does("Category.Name")(lambda self: self._d["name"])
does("Category.GetCategory")(lambda doc, key: category(key._name[4:]) if isinstance(key, Enum) else next(
    (category(e._d["category"]) for e in world.elements.values() if e._d["category"] and category(e._d["category"]).Id == key), None))

UNIQUE = {"Views": "ViewType", "Levels": None, "Grids": None}


def bad_name(text):
    return not text.strip() or bool(set(text) & set("{}[]|;<>?`~\\:"))


does("NamingUtils.IsValidName")(lambda text: not bad_name(text))


@sets("Element.Name")
def rename(self, text):
    world.touch(self, "Name")
    if text is None or bad_name(text) and self._d["category"] != "Rooms":
        raise net("Exceptions.ArgumentException", "name cannot include prohibited characters, such as \"{, }, [, ], |, ;, less-than sign, "
                  "greater-than sign, ?, `, ~\".")
    group = self._d["category"]
    if group in UNIQUE or self._d["is_type"]:
        key = UNIQUE.get(group)
        for other in world.elements.values():
            if other is not self and other._d["category"] == group and other._d["is_type"] == self._d["is_type"] \
                    and other._d["name"].lower() == text.lower() and (not key or other._d.get(key) == self._d.get(key)) \
                    and other._d.get("FamilyName") == self._d.get("FamilyName"):
                raise net("Exceptions.ArgumentException", "Name must be unique.")
    self._d["name"] = text


def parameter(el, key):
    return bare("Parameter", element=el, key=key)


@does("Element.get_Parameter")
def _(self, key):
    if not isinstance(key, Enum):
        if isinstance(key, revit_type(DB + "Definition")):
            return parameter(self, key._d["key"]) if key._d["key"] in self._p else None
        raise NotRehearsed("get_Parameter with a GUID or ForgeTypeId")
    if key._name in self._p:
        return parameter(self, key._name)
    if key._name not in PARAMETERS:
        world.note("%s is not in the stand-in model: get_Parameter gave None" % key._name)
    return None


@does("Element.LookupParameter")
def _(self, name):
    for key, spec in self._p.items():
        if spec[3] == name:
            return parameter(self, key)
    known = any(spec[0] == name for spec in PARAMETERS.values())
    if not known:
        world.note("the parameter '%s' is not in the stand-in model; give it with --param \"%s=value\"" % (name, name))
    return None


@does("Element.GetParameters")
def _(self, name):
    return listed([parameter(self, k) for k, s in self._p.items() if s[3] == name], DB + "Parameter")


does("Element.Parameters", "Element.ParametersMap", "Element.GetOrderedParameters")(
    lambda self: listed([parameter(self, k) for k in self._p], DB + "Parameter"))


def spec_of(p):
    return p._d["element"]._p[p._d["key"]]


def held(p):
    storage, value, _ro, _label, field = spec_of(p)
    return p._d["element"]._d.get(field) if field else value


does("Parameter.StorageType")(lambda p: enum_value(DB + "StorageType", spec_of(p)[0]))
does("Parameter.IsReadOnly")(lambda p: spec_of(p)[2])
does("Parameter.UserModifiable")(lambda p: not spec_of(p)[2])
does("Parameter.IsShared")(lambda p: False)
does("Parameter.HasValue")(lambda p: held(p) not in (None, ""))
does("Parameter.Element")(lambda p: p._d["element"])
does("Parameter.Definition")(lambda p: bare("InternalDefinition", key=p._d["key"], label=spec_of(p)[3]))
does("Parameter.Id")(lambda p: eid(int(enum_value(DB + "BuiltInParameter", p._d["key"])) if p._d["key"] in PARAMETERS else 5000))
does("Definition.Name")(lambda d: d._d["label"])
does("InternalDefinition.BuiltInParameter")(lambda d: enum_value(DB + "BuiltInParameter", d._d["key"] if d._d["key"] in PARAMETERS
                                                                else "INVALID"))
does("Definition.GetDataType")(lambda d: bare("ForgeTypeId", TypeId=MEASURES.get(d._d["key"], "SpecTypeId.String.Text")))
does("Parameter.AsString")(lambda p: held(p) if spec_of(p)[0] == "String" else None)
does("Parameter.AsDouble")(lambda p: float(held(p) or 0) if spec_of(p)[0] == "Double" else 0.0)
does("Parameter.AsInteger")(lambda p: int(held(p) or 0) if spec_of(p)[0] == "Integer" else 0)
does("Parameter.AsElementId")(lambda p: held(p) or eid(-1) if spec_of(p)[0] == "ElementId" else eid(-1))


@does("Parameter.AsValueString")
def _(p, *_options):
    value, storage = held(p), spec_of(p)[0]
    if value is None:
        return None
    if storage == "ElementId":
        el = world.elements.get(value._d["number"])
        return el._d["name"] if el else ""
    if storage == "Double":
        size, digits, end = factor(unit_of(bare("ForgeTypeId", TypeId=MEASURES[p._d["key"]])))
        return "%.*f%s" % (digits, value * size, end)
    return str(value)


@does("Parameter.Set")
def _(p, value):
    el, spec = p._d["element"], spec_of(p)
    if spec[2]:
        raise net("Exceptions.InvalidOperationException", "The parameter is read-only.")
    kinds = {"String": str, "Double": (int, float), "Integer": int, "ElementId": revit_type(DB + "ElementId")}
    if value is not None and not isinstance(value, kinds[spec[0]]):
        world.refused_set = (spec[3], spec[0], world.checker.told(static_value(value)))
        return False
    if spec[0] == "Double" and type(value) is int:
        world.note("Set(%d) on '%s', which stores a Double: Autodesk's page allows a whole number only for Integer. Use float(...)" % (value, spec[3]))
    if spec[4] == "name":
        rename(el, value)
    elif spec[4] == "SheetNumber":
        el.SheetNumber = value
    else:
        world.touch(el, spec[3])
        if spec[4]:
            el._d[spec[4]] = value
        else:
            spec[1] = value
        if spec[3] == "Mark" and value and any(o is not el and o._p.get("ALL_MODEL_MARK", [0, 0])[1] == value
                                               for o in world.elements.values()):
            world.warnings.append("Elements have duplicate 'Mark' values.")
    return True


@does("Element.ChangeTypeId")
def _(self, kind):
    world.touch(self, "Type")
    self._d["type_id"] = kind
    return eid(-1)


@does("Element.Location")
def _(self):
    d = self._d
    if d.get("point"):
        return bare("LocationPoint", element=self, Point=xyz(*d["point"]), Rotation=0.0)
    if d.get("line"):
        return bare("LocationCurve", element=self, Curve=bare("Line", ends=tuple(xyz(*p) for p in d["line"]), IsBound=True))
    return None if d["category"] == "Rooms" else bare("Location", element=self)


@sets("LocationPoint.Point")
def _(self, point):
    move(self._d["element"], [a - b for a, b in zip(three(point), self._d["element"]._d["point"])])


@does("Location.Move")
def _(self, by):
    move(self._d["element"], three(by))
    return True


def move(el, by):
    world.touch(el, "Location")
    if el._d["Pinned"]:
        raise net("Exceptions.InvalidOperationException", "The element is pinned.")
    if el._d.get("point"):
        el._d["point"] = tuple(a + b for a, b in zip(el._d["point"], by))
    elif el._d.get("line"):
        el._d["line"] = tuple(tuple(a + b for a, b in zip(p, by)) for p in el._d["line"])


@does("ElementTransformUtils.MoveElement")
def _(doc, one, by):
    move(must(one), three(by))


@does("ElementTransformUtils.MoveElements")
def _(doc, ids, by):
    for one in ids:
        move(must(one), three(by))


def must(one):
    if one._d["number"] not in world.elements:
        raise net("Exceptions.ArgumentException", "The ElementId does not correspond to an Element in the document.")
    return world.elements[one._d["number"]]


@does("Element.get_BoundingBox")
def _(self, view):
    d = self._d
    if d["category"] in ("ScheduleGraphics", "Viewports"):
        (x, y, _z), (w, h) = d["point"], must(d.get("ScheduleId") or d["ViewId"])._d["size"]
        return box((x, y - h, 0), (x + w, y, 0)) if "ScheduleId" in d else box((x - w / 2, y - h / 2, 0), (x + w / 2, y + h / 2, 0))
    points = [d["point"]] if d.get("point") else d.get("line")
    if d["category"] == "TitleBlocks":
        return box((0, 0, 0), (2.76, 1.95, 0))
    if not points:
        return None
    low = [min(p[i] for p in points) - 0.5 for i in range(3)]
    return box(low, [max(p[i] for p in points) + 0.5 for i in range(3)])


def box(low, high):
    return bare("BoundingBoxXYZ", Min=xyz(*low), Max=xyz(*high), Enabled=True)


does("FamilyInstance.Symbol")(lambda self: world.elements[self._d["type_id"]._d["number"]])
does("Wall.WallType")(lambda self: world.elements[self._d["type_id"]._d["number"]])
does("FamilyInstance.Room")(lambda self: world.elements.get(self._d.get("room")))
does("FamilySymbol.Family")(lambda self: world.elements[self._d["family"]])


@does("FamilySymbol.Activate")
def _(self):
    world.touch(self, "IsActive")
    self._d["IsActive"] = True


does("DatumPlane.Name")(lambda self: self._d["name"])
does("SpatialElement.Level", "FamilyInstance.Host")(lambda self: world.elements.get(
    (self._d["LevelId"] if "Number" in self._d else self._d["host"])._d["number"]))


# --- views and sheets ----------------------------------------------------------------------------------

@sets("ViewSheet.SheetNumber")
def _(self, text):
    world.touch(self, "Sheet Number")
    if bad_name(text):
        raise net("Exceptions.ArgumentException", "The sheet number contains invalid characters.")
    if any(e is not self and e._d.get("SheetNumber") == text for e in world.elements.values()):
        raise net("Exceptions.ArgumentException", "Sheet number is already in use.")
    self._d["SheetNumber"] = text


@does("ViewSheet.Create")
def _(doc, block):
    world.touch(None, "sheet")
    if block._d["number"] != -1 and world.elements.get(block._d["number"]) is None:
        raise net("Exceptions.ArgumentException", "The titleblock type is not valid.")
    used = {e._d.get("SheetNumber") for e in world.elements.values()}
    number = next("A%d" % i for i in range(900, 999) if "A%d" % i not in used)
    return make_sheet(number, "Unnamed", block)


def make_view(kind, name, view_type, **values):
    start = dict(ViewType=enum_value(DB + "ViewType", view_type), IsTemplate=False, Scale=100, ViewTemplateId=eid(-1), primary=eid(-1),
                 CropBoxActive=view_type in ("FloorPlan", "Section"), CropBoxVisible=False, CanBePrinted=True, Title=view_type + ": " + name,
                 size=(1.0, 0.7), GenLevel=None)
    start.update(values)
    return add(kind, name, "Views", **start)


def make_sheet(number, name, block=None, **values):
    sheet = make_view("ViewSheet", name, "DrawingSheet", SheetNumber=number, IsPlaceholder=False, revisions=(), **values)
    sheet._d["category"] = "Sheets"
    for key in FIELDS["Sheets"]:
        label, storage, field = PARAMETERS[key]
        sheet._p[key] = [storage, None, False, label, field]
    if block is not None and block._d["number"] > 0:
        add("FamilyInstance", "A1", "TitleBlocks", type_id=block, OwnerViewId=eid(sheet._d["id"]), point=(0, 0, 0), SuperComponent=None)
    return sheet


does("View.GetPrimaryViewId")(lambda self: self._d["primary"])
does("View.GetDependentViewIds")(lambda self: listed([eid(n) for n, e in world.elements.items() if e._d.get("primary") == eid(self._d["id"])],
                                                     DB + "ElementId"))
does("ViewSheet.GetAllRevisionIds", "ViewSheet.GetAdditionalRevisionIds")(lambda self: listed(self._d["revisions"], DB + "ElementId"))
does("ViewSheet.GetAllViewports")(lambda self: listed([eid(n) for n, e in world.elements.items()
                                                       if e._d.get("SheetId") == eid(self._d["id"]) and "ViewId" in e._d], DB + "ElementId"))
does("ViewSheet.GetAllPlacedViews")(lambda self: listed([e._d["ViewId"] for e in world.elements.values()
                                                         if e._d.get("SheetId") == eid(self._d["id"]) and "ViewId" in e._d], DB + "ElementId"))


@sets("View.Scale")
def _(self, value):
    world.touch(self, "Scale")
    if self._d["ViewTemplateId"]._d["number"] > 0:
        raise net("Exceptions.InvalidOperationException", "The parameter is read-only: the scale is set by the view template.")
    self._d["Scale"] = value


@does("Viewport.CanAddViewToSheet")
def _(doc, sheet, view):
    one = must(view)
    kind = str(one._d.get("ViewType"))
    if one._d.get("IsTemplate") or kind in ("DrawingSheet", "Schedule", "ProjectBrowser"):
        return False
    return kind == "Legend" or not any(e._d.get("ViewId") == view for e in world.elements.values())


@does("Viewport.Create")
def _(doc, sheet, view, point):
    if not DOES[full("Viewport.CanAddViewToSheet")](doc, sheet, view):
        raise net("Exceptions.ArgumentException", "viewId cannot be added to the ViewSheet.")
    world.touch(None, "viewport")
    return add("Viewport", "Viewport", "Viewports", SheetId=sheet, ViewId=view, point=three(point), OwnerViewId=sheet,
               Rotation=enum_value(DB + "ViewportRotation", "None"))


def port_size(self):
    return must(self._d["ViewId"])._d["size"]


does("Viewport.GetBoxCenter")(lambda self: xyz(*self._d["point"]))


@does("Viewport.SetBoxCenter")
def _(self, point):
    move(self, [a - b for a, b in zip(three(point), self._d["point"])])


@does("Viewport.GetBoxOutline")
def _(self):
    (x, y, _z), (w, h) = self._d["point"], port_size(self)
    return bare("Outline", MinimumPoint=xyz(x - w / 2, y - h / 2), MaximumPoint=xyz(x + w / 2, y + h / 2))


@does("Viewport.GetLabelOutline")
def _(self):
    (x, y, _z), (w, h) = self._d["point"], port_size(self)
    return bare("Outline", MinimumPoint=xyz(x - w / 2, y - h / 2 - 0.05), MaximumPoint=xyz(x, y - h / 2 - 0.01))


does("ScheduleSheetInstance.Point")(lambda self: xyz(*self._d["point"]))
does("Outline.IsEmpty")(lambda self: False)


@does("ScheduleSheetInstance.Create")
def _(doc, sheet, view, point):
    world.touch(None, "schedule")
    return add("ScheduleSheetInstance", must(view)._d["name"], "ScheduleGraphics", ScheduleId=view, OwnerViewId=sheet, point=three(point),
               IsTitleblockRevisionSchedule=False)


# --- the document --------------------------------------------------------------------------------------

does("Document.Equals")(lambda self, other: self is other)
does("Document.IsModifiable")(lambda self: any(t._d["level"] == "Transaction" for t in world.open))
does("Document.IsWorkshared")(lambda self: world.workshared)
does("Document.Application")(lambda self: world.app)
does("Document.ActiveView")(lambda self: world.elements[world.active])
does("Document.GetWarnings")(lambda self: listed([failure(t) for t in world.warnings], DB + "FailureMessage"))
does("Document.ProjectInformation")(lambda self: next(e for e in world.elements.values() if type(e)._full == DB + "ProjectInfo"))
does("Document.Phases")(lambda self: listed([e for e in world.elements.values() if type(e)._full == DB + "Phase"], DB + "Phase"))
does("Document.GetWorksharingCentralModelPath")(lambda self: bare("ModelPath", path="C:\\Central\\Rehearsal.rvt"))
does("ModelPathUtils.ConvertModelPathToUserVisiblePath")(lambda path: path._d["path"])
does("Document.GetDefaultElementTypeId")(lambda self, group: eid(-1))


@does("Document.GetElement")
def _(self, key):
    if isinstance(key, str):
        return next((e for e in world.elements.values() if e._d["UniqueId"] == key), None)
    if type(key)._full == DB + "Reference":
        key = key._d["ElementId"]
    return world.elements.get(key._d["number"])


@does("Document.Regenerate")
def _(self):
    if not self.IsModifiable:
        raise net("Exceptions.InvalidOperationException", "Modification of the document is forbidden: there is no open transaction.")


@does("Document.Delete")
def delete(self, what):
    ids, gone = (what if isinstance(what, list) else [what]), []
    for one in ids:
        el = must(one)
        world.touch(el, "deleted")
        if el._d["Pinned"]:
            world.warnings.append("A pinned element was deleted.")            # Element.Pinned, API reference: a warning is issued
        todo = [el]
        while todo:
            each = todo.pop()
            if each._d["id"] not in world.elements:
                continue
            del world.elements[each._d["id"]]
            object.__setattr__(each, "_dead", True)
            gone.append(eid(each._d["id"]))
            mine = eid(each._d["id"])
            todo += [e for e in world.elements.values() if mine in (e._d.get("host"), e._d.get("ViewId"), e._d["OwnerViewId"],
                                                                    e._d.get("primary"), e._d["type_id"])]
    return listed(gone, DB + "ElementId")


@does("Reference.()")
def _(self, el):
    self._d["ElementId"] = eid(el._d["id"])


# collectors
def native(kind):
    return kind.startswith(DB + "Architecture.Room") or kind in (DB + "Area", DB + "Mechanical.Space")


@does("FilteredElementCollector.()")
def _(self, doc, view=None, *_more):
    self._d["found"] = [e for e in world.elements.values() if view is None or not e._d["is_type"] and (
        e._d["OwnerViewId"] == view if str(must(view)._d["ViewType"]) == "DrawingSheet" else
        e._d["category"] in ("Doors", "Walls", "Rooms", "Windows") and world.traps.get(e._d["id"], ("",))[0] not in ("unplaced", "option"))]


def collect(self, keep):
    self._d["found"] = [e for e in self._d["found"] if keep(e)]
    self._d["filtered"] = True
    return self


def of_class(kind):
    if native(kind._full):
        raise net("Exceptions.ArgumentException", "Input type(%s) is of an element type that exists in the API, but not in Revit's native "
                  "object model. Try using %s instead, and then postprocessing the results to find the elements of interest." % (
                      kind._full, DB + "SpatialElement"))
    return lambda e: isinstance(e, kind)


def of_category(key):
    name = key._name[4:] if isinstance(key, Enum) else None
    if name is None:
        return lambda e: bool(e._d["category"]) and category(e._d["category"]).Id == key
    if not any(e._d["category"] == name for e in world.elements.values()) and not world.empty:
        world.note("the stand-in model has no %s" % name)
    return lambda e: e._d["category"] == name


def passes(one):
    kind, args = type(one)._full, one._d.get("arguments", ())
    if kind in (DB + "ElementCategoryFilter", DB + "ElementClassFilter"):
        test = of_category(args[0]) if kind.endswith("CategoryFilter") else of_class(args[0])
        return (lambda e: not test(e)) if len(args) > 1 and args[1] else test
    if kind == DB + "ElementMulticategoryFilter":
        tests = [of_category(c) for c in args[0]]
        return lambda e: any(t(e) for t in tests)
    if kind == DB + "ElementMulticlassFilter":
        tests = [of_class(c) for c in args[0]]
        return lambda e: any(t(e) for t in tests)
    if kind in (DB + "LogicalAndFilter", DB + "LogicalOrFilter"):
        tests = [passes(f) for f in (args[0] if len(args) == 1 else args)]
        return lambda e: (all if "And" in kind else any)(t(e) for t in tests)
    if kind == DB + "ElementIsElementTypeFilter":
        return lambda e: e._d["is_type"] != bool(args and args[0])
    if kind == DB + "ElementLevelFilter":
        return lambda e: e._d["LevelId"] == args[0]
    raise NotRehearsed("the filter " + db_api.short(kind))


does("FilteredElementCollector.OfClass")(lambda self, kind: collect(self, of_class(kind)))
does("FilteredElementCollector.OfCategory", "FilteredElementCollector.OfCategoryId")(lambda self, key: collect(self, of_category(key)))
does("FilteredElementCollector.WhereElementIsNotElementType")(lambda self: collect(self, lambda e: not e._d["is_type"]))
does("FilteredElementCollector.WhereElementIsElementType")(lambda self: collect(self, lambda e: e._d["is_type"]))
does("FilteredElementCollector.WherePasses")(lambda self, one: collect(self, passes(one)))
does("FilteredElementCollector.OwnedByView")(lambda self, view: collect(self, lambda e: e._d["OwnerViewId"] == view))
does("FilteredElementCollector.WhereElementIsViewIndependent")(lambda self: collect(self, lambda e: e._d["OwnerViewId"] == eid(-1)))
does("FilteredElementCollector.Excluding")(lambda self, ids: collect(self, lambda e: eid(e._d["id"]) not in ids))


def results(self):
    if not self._d.get("filtered"):
        raise net("Exceptions.InvalidOperationException", "The collector does not have a filter applied. Extraction or iteration of elements "
                  "is not permitted without a filter.")
    return list(self._d["found"])


does("FilteredElementCollector.iter")(results)
does("FilteredElementCollector.ToElements")(lambda self: listed(results(self), DB + "Element"))
does("FilteredElementCollector.ToElementIds")(lambda self: listed([eid(e._d["id"]) for e in results(self)], DB + "ElementId"))
does("FilteredElementCollector.FirstElement")(lambda self: (results(self) or [None])[0])
does("FilteredElementCollector.FirstElementId")(lambda self: eid(results(self)[0]._d["id"]) if results(self) else eid(-1))
does("FilteredElementCollector.GetElementCount")(lambda self: len(results(self)))
does("ElementFilter.PassesFilter")(lambda self, *args: passes(self)(args[0] if len(args) == 1 else must(args[1])))


# --- transactions --------------------------------------------------------------------------------------

def status(name):
    return enum_value(DB + "TransactionStatus", name)


@does("Transaction.()", "SubTransaction.()", "TransactionGroup.()")
def _(self, doc, name=""):
    self._d.update(name=name, status="Uninitialized", level=type(self)._full.rsplit(".", 1)[1])


@does("Transaction.Start", "SubTransaction.Start", "TransactionGroup.Start")
def _(self, name=None):
    level, inside = self._d["level"], [t._d["level"] for t in world.open]
    if world.outside:
        raise net("Exceptions.InvalidOperationException", "Starting a transaction from an external application running outside of API "
                  "context is not allowed.")
    if self._d["status"] == "Started":
        raise net("Exceptions.InvalidOperationException", "The transaction has already been started.")
    if level != "SubTransaction" and "Transaction" in inside:
        raise net("Exceptions.InvalidOperationException", "Starting a new transaction is not permitted. It could be because another "
                  "transaction already started and has not been completed yet, or the document is in a state in which it cannot start a new "
                  "transaction (e.g. during failure handling or a read-only mode, which could be either permanent or temporary).")
    if level == "SubTransaction" and "Transaction" not in inside:
        raise net("Exceptions.InvalidOperationException", "A sub-transaction can only be active inside an open Transaction.")
    if level == "Transaction" and not (name or self._d["name"]):
        raise net("Exceptions.InvalidOperationException", "The transaction does not have a name assigned yet.")
    self._d.update(status="Started", saved=world.snapshot(), name=name or self._d["name"], undo=len(world.undo), warned=len(world.warnings))
    world.open.append(self)
    return status("Started")


def started(self, what):
    if self._d["status"] != "Started":
        raise net("Exceptions.InvalidOperationException", "The transaction has not been started (the current status is not 'Started'), so it "
                  "cannot be %s." % what)
    if world.open[-1] is not self:
        raise net("Exceptions.InvalidOperationException", "A transaction inside this one is still open.")
    world.open.pop()


@does("Transaction.Commit", "SubTransaction.Commit", "TransactionGroup.Commit", "TransactionGroup.Assimilate")
def commit(self, *_options):
    started(self, "committed")
    if self._d["level"] == "Transaction":
        fresh = world.warnings[self._d["warned"]:]
        handler = self._d.get("handler")
        left, answer = list(fresh), "Continue"
        if handler is not None and fresh:
            access = bare("FailuresAccessor", messages=[failure(t) for t in fresh])
            answer = str(handler.PreprocessFailures(access))
            left = [m._d["text"] for m in access._d["messages"]]
        if world.refuse or world.foreign or answer == "ProceedWithRollBack":
            world.restore(self._d["saved"])
            world.refused += 1
            self._d["status"] = "RolledBack"
            return status("RolledBack")
        world.warning_dialogs += bool(left)
        world.commits += 1
        world.undo.append(self._d["name"])
    self._d["status"] = "Committed"
    return status("Committed")


@does("TransactionGroup.Assimilate")
def _(self):
    out = commit(self)
    if len(world.undo) > self._d["undo"]:
        world.undo[self._d["undo"]:] = [self._d["name"]]
    return out


@does("Transaction.RollBack", "SubTransaction.RollBack", "TransactionGroup.RollBack")
def back(self, *_options):
    started(self, "rolled back")
    world.restore(self._d["saved"])
    del world.undo[self._d["undo"]:]
    self._d["status"] = "RolledBack"
    return status("RolledBack")


for _kind in ("Transaction", "SubTransaction", "TransactionGroup"):
    does(_kind + ".HasStarted")(lambda self: self._d["status"] != "Uninitialized")
    does(_kind + ".HasEnded")(lambda self: self._d["status"] in ("Committed", "RolledBack"))
    does(_kind + ".GetStatus")(lambda self: status(self._d["status"]))
    does(_kind + ".GetName")(lambda self: self._d["name"])
    does(_kind + ".SetName")(lambda self, name: self._d.update(name=name))
does("Transaction.GetFailureHandlingOptions")(lambda self: bare("FailureHandlingOptions", handler=self._d.get("handler")))
does("Transaction.SetFailureHandlingOptions")(lambda self, options: self._d.update(handler=options._d["handler"]))


@does("FailureHandlingOptions.SetFailuresPreprocessor")
def _(self, handler):
    self._d["handler"] = handler
    return self


for _name in ("SetClearAfterRollback", "SetForcedModalHandling", "SetDelayedMiniWarnings", "SetTransactionFinalizer"):
    does("FailureHandlingOptions." + _name)(lambda self, *_value: self)


def failure(text):
    return bare("FailureMessageAccessor", text=text)


does("FailuresAccessor.GetFailureMessages")(lambda self, *_severity: listed(self._d["messages"], DB + "FailureMessageAccessor"))
does("FailuresAccessor.DeleteWarning")(lambda self, one: self._d["messages"].remove(one))
does("FailuresAccessor.DeleteAllWarnings")(lambda self: self._d["messages"].clear())
does("FailureMessageAccessor.GetSeverity", "FailureMessage.GetSeverity")(lambda self: enum_value(DB + "FailureSeverity", "Warning"))
does("FailureMessageAccessor.GetDescriptionText", "FailureMessage.GetDescriptionText")(lambda self: self._d["text"])
does("FailureMessage.GetFailingElements")(lambda self: listed([], DB + "ElementId"))


# worksharing
def trap_of(one):
    return world.traps.get(one._d["number"], (None, ""))[0]


@does("WorksharingUtils.GetCheckoutStatus")
def _(doc, one, *owner):
    name = "OwnedByOtherUser" if trap_of(one) == "owned" else "NotOwned"
    if owner and hasattr(owner[0], "Value"):
        owner[0].Value = "Ana" if trap_of(one) == "owned" else ""
    return enum_value(DB + "CheckoutStatus", name)


does("WorksharingUtils.GetModelUpdatesStatus")(lambda doc, one: enum_value(
    DB + "ModelUpdatesStatus", "UpdatedInCentral" if trap_of(one) == "stale" else "CurrentWithCentral"))
does("WorksharingUtils.GetWorksharingTooltipInfo")(lambda doc, one: bare(
    "WorksharingTooltipInfo", Owner="Ana" if trap_of(one) == "owned" else "", Creator="Ajay", LastChangedBy="Ana"))
does("WorksharingUtils.CheckoutElements")(lambda doc, ids, *_more: listed([i for i in ids if trap_of(i) != "owned"], DB + "ElementId"))


# --- the user interface --------------------------------------------------------------------------------

does("UI.UIApplication.ActiveUIDocument")(lambda self: world.uidoc)
does("UI.UIApplication.Application")(lambda self: world.app)
does("UI.UIApplication.MainWindowHandle")(lambda self: 0)
does("UI.UIDocument.Document")(lambda self: world.doc)
does("UI.UIDocument.Application")(lambda self: world.uiapp)
does("UI.UIDocument.ActiveView", "UI.UIDocument.ActiveGraphicalView")(lambda self: world.elements[world.active])
does("UI.UIDocument.Selection")(lambda self: bare("UI.Selection.Selection"))
does("UI.UIDocument.RefreshActiveView", "UI.UIDocument.UpdateAllOpenViews")(lambda self: None)
does("UI.UIDocument.ShowElements")(lambda self, *_what: None)


@sets("UI.UIDocument.ActiveView")
def _(self, view):
    world.active = view._d["id"]


does("UI.UIDocument.RequestViewChange")(lambda self, view: setattr(world, "active", view._d["id"]))
does("UI.Selection.Selection.GetElementIds")(lambda self: listed([eid(n) for n in world.selection if n in world.elements], DB + "ElementId"))


@does("UI.Selection.Selection.SetElementIds")
def _(self, ids):
    world.selection = [i._d["number"] for i in ids]


def esc(label):
    if world.ask("pick: " + label):
        raise net("Exceptions.OperationCanceledException", "The user aborted the pick operation.")


def pickable(allowed):
    out = [e for e in world.elements.values() if e._d["category"] in ("Doors", "Walls") and not e._d["is_type"]]
    return [e for e in out if allowed is None or allowed.AllowElement(e)]


def pick_args(args):
    allowed = next((a for a in args if isinstance(a, NetObject)), None)
    return allowed, next((a for a in args if isinstance(a, str)), "")


@does("UI.Selection.Selection.PickObject")
def _(self, kind, *args):
    allowed, text = pick_args(args)
    esc(text)
    found = pickable(allowed)
    if not found:
        raise net("Exceptions.OperationCanceledException", "The user aborted the pick operation.")
    return bare("Reference", ElementId=eid(found[(world.asks.count("pick: " + " ".join(text.split())[:64]) - 1) % len(found)]._d["id"]))


@does("UI.Selection.Selection.PickObjects")
def _(self, kind, *args):
    allowed, text = pick_args(args)
    esc(text)
    return listed([bare("Reference", ElementId=eid(e._d["id"])) for e in pickable(allowed)], DB + "Reference")


@does("UI.Selection.Selection.PickElementsByRectangle")
def _(self, *args):
    allowed, text = pick_args(args)
    esc(text)
    return listed(pickable(allowed), DB + "Element")


@does("UI.Selection.Selection.PickPoint")
def _(self, *args):
    esc(pick_args(args)[1])
    return xyz(10, 10)


@does("UI.Selection.Selection.PickBox")
def _(self, *args):
    esc(pick_args(args)[1])
    return bare("UI.Selection.PickedBox", Min=xyz(0.1, 0.1), Max=xyz(2.5, 1.9))


@does("UI.TaskDialog.()")
def _(self, title):
    self._d.update(Title=title, links=[])


@does("UI.TaskDialog.AddCommandLink")
def _(self, link, text, *_more):
    self._d["links"].append((str(link), text))


@does("UI.TaskDialog.Show")
def _(*args):
    def result(name):
        return enum_value(UI + "TaskDialogResult", name)
    if args and isinstance(args[0], NetObject):
        d = args[0]._d
        text = " ".join(str(d.get(k) or "") for k in ("MainInstruction", "MainContent"))
        buttons, links = str(d.get("CommonButtons", "Ok")), d["links"]
    else:
        text, buttons, links = args[1], str(args[2]) if len(args) > 2 else "Ok", []
    world.tell("message", text)
    if links:
        return result("Cancel" if world.ask(text) else links[0][0])
    if "No" in buttons.split(", ") or "Cancel" in buttons:
        out = world.ask(text, soft="No" in buttons.split(", "))
        return result(("No" if "No" in buttons.split(", ") else "Cancel") if out else "Yes" if "Yes" in buttons else "Ok")
    return result("Ok")


does("UI.UIThemeManager.CurrentTheme")(lambda: enum_value(UI + "UITheme", "Light"))
does("ApplicationServices.Application.VersionNumber")(lambda self: str(world.year))


@does("UI.ExternalEvent.Create")
def _(handler):
    if world.outside:
        raise net("Exceptions.InvalidOperationException", "Attempting to create an ExternalEvent outside of a standard API execution")
    return bare("UI.ExternalEvent", handler=handler, ended=False)


does("UI.ExternalEvent.IsPending")(lambda self: self in world.events)


@does("UI.ExternalEvent.Raise")
def _(self):
    if self in world.events:
        return enum_value(UI + "ExternalEventRequest", "Pending")
    world.events.append(self)
    return enum_value(UI + "ExternalEventRequest", "Accepted")


# --- the model -----------------------------------------------------------------------------------------

def build():
    """A small project with the cases that break tools. World.traps: element id -> (kind, words)."""
    w = world
    w.app = bare("ApplicationServices.Application", VersionName="Autodesk Revit %d" % w.year, Username="Ajay", VersionBuild="rehearsal",
                 ShortCurveTolerance=0.00256)
    w.doc = bare("Document", Title="Rehearsal", PathName="C:\\Models\\Rehearsal.rvt", IsFamilyDocument=False, IsReadOnly=False,
                 IsDetached=False, IsModelInCloud=False, IsLinked=False, IsModified=False)
    w.uiapp, w.uidoc = bare("UI.UIApplication"), bare("UI.UIDocument")
    trap = lambda el, kind, words: w.traps.update({el._d["id"]: (kind, words)}) or el
    add("ProjectInfo", "Project Information", "ProjectInformation", Number="001")
    phases = [add("Phase", n) for n in ("Existing", "New Construction")]
    new = eid(phases[1]._d["id"])
    levels = [add("Level", n, "Levels", Elevation=z, ProjectElevation=z) for n, z in (("Level 1", 0.0), ("Level 2", 11.5))]
    ground, upper = [eid(l._d["id"]) for l in levels]
    plan = make_view("ViewPlan", "Level 1", "FloorPlan", GenLevel=levels[0])
    w.active = plan._d["id"]
    if w.empty:
        return
    for name in "A1":
        add("Grid", name, "Grids", line=((0, 0, 0), (0, 60, 0)), IsCurved=False)
    # doors
    family = add("Family", "T\u00fcr einfl\u00fcgelig", None)
    door_types = [add("FamilySymbol", n, "Doors", is_type=True, FamilyName="T\u00fcr einfl\u00fcgelig", family=family._d["id"], IsActive=n != "1000 x 2100",
                      params={"DOOR_FIRE_RATING": r}) for n, r in (("900 x 2100", "EI30"), ("1000 x 2100", None))]
    wall_type = add("WallType", "Generic - 200mm", "Walls", is_type=True, FamilyName="Basic Wall", Width=200 / 304.8,
                    Kind=enum_value(DB + "WallKind", "Basic"))
    walls = [add("Wall", "Generic - 200mm", "Walls", LevelId=ground, type_id=eid(wall_type._d["id"]), line=((0, 10 * i, 0), (30, 10 * i, 0)),
                 length=30.0, Width=200 / 304.8, CreatedPhaseId=new, params={"WALL_USER_HEIGHT_PARAM": 9.84, "WALL_BASE_OFFSET": 0.0})
             for i in range(4)]
    group = add("Group", "Flat type A", "IOSModelGroups")
    option = add("DesignOption", "Option 2", None, IsPrimary=False)

    def door(mark, i, **values):
        start = dict(LevelId=ground if i < 8 else upper, type_id=eid(door_types[i % 2]._d["id"]), host=eid(walls[i % 4]._d["id"]), CreatedPhaseId=new,
                     point=(3.0 * i + 2, 10.0 * (i % 4), 0.0 if i < 8 else 11.5), SuperComponent=None, params={"ALL_MODEL_MARK": mark})
        start.update(values)
        return add("FamilyInstance", "900 x 2100" if i % 2 == 0 else "1000 x 2100", "Doors", label="Door", **start)
    doors = [door(m, i) for i, m in enumerate(("101", "102", None, "", "105", "105", None))]
    trap(door(None, 7, GroupId=eid(group._d["id"])), "group", "in a group")
    trap(door(None, 8, DesignOption=option), "option", "in a secondary design option")
    trap(door("99", 9, DemolishedPhaseId=new, CreatedPhaseId=eid(phases[0]._d["id"])), "demolished", "demolished")
    trap(door(None, 10, SuperComponent=doors[0]), "nested", "nested in another family")
    trap(door("110", 11, Pinned=True), "pinned", "pinned")
    trap(walls[3], "pinned", "pinned")
    walls[3]._d["Pinned"] = True
    window_type = add("FamilySymbol", "1200 x 1500", "Windows", is_type=True, FamilyName="Fixed", family=family._d["id"], IsActive=True)
    for i in range(2):
        add("FamilyInstance", "1200 x 1500", "Windows", label="Window", LevelId=ground, type_id=eid(window_type._d["id"]), host=eid(walls[i]._d["id"]),
            CreatedPhaseId=new, point=(15.0, 10.0 * i, 3.0), SuperComponent=None, params={"ALL_MODEL_MARK": "W%d" % (i + 1)})
    # rooms: one was deleted from the plan and lives on in the schedules, with no place and no area
    for i, (number, name, area) in enumerate((("1.01", "Office", 215.0), ("1.02", "K\u00fcche", 129.0), ("1.02", "Store", 40.0), ("1.04", "Room", 0.0))):
        room = add("Architecture.Room", name, "Rooms", Number=number, Area=area, LevelId=ground, CreatedPhaseId=new, Perimeter=area and 60.0,
                   Volume=0.0, point=(5.0 + 12 * i, 5.0, 0.0) if area else None)
        if not area:
            trap(room, "unplaced", "not placed")
    # views
    template = make_view("ViewPlan", "Architectural Plan", "FloorPlan", IsTemplate=True)
    make_view("ViewPlan", "Old plan template", "FloorPlan", IsTemplate=True)
    level2 = make_view("ViewPlan", "Level 2", "FloorPlan", GenLevel=levels[1], ViewTemplateId=eid(template._d["id"]))
    make_view("ViewPlan", "Level 2 - Dependent 1", "FloorPlan", GenLevel=levels[1], primary=eid(level2._d["id"]))
    make_view("ViewPlan", "Level 1", "CeilingPlan", GenLevel=levels[0])
    make_view("View3D", "{3D}", "ThreeD", size=(1.2, 0.9), IsPerspective=False)
    section = make_view("ViewSection", "Section 1", "Section", size=(0.9, 0.4))
    legend = make_view("View", "Door Legend", "Legend", size=(0.5, 0.4))
    make_view("ViewDrafting", "Detail 1", "DraftingView", size=(0.4, 0.3))
    make_view("ViewSchedule", "Door Schedule", "Schedule", IsTitleblockRevisionSchedule=False, IsInternalKeynoteSchedule=False)
    # sheets
    block = add("FamilySymbol", "A1 metric", "TitleBlocks", is_type=True, FamilyName="A1 metric", family=family._d["id"], IsActive=True)
    issued = add("Revision", "Issued for tender", "Revisions", Issued=True, SequenceNumber=1, Description="Issued for tender", RevisionDate="01.12.2026")
    a101 = make_sheet("A101", "Ground floor", eid(block._d["id"]))
    trap(make_sheet("A102", "First floor", eid(block._d["id"]), ), "issued", "already issued")._d["revisions"] = (eid(issued._d["id"]),)
    make_sheet("A103", "Details", eid(block._d["id"]))
    trap(make_sheet("A199", "Consultant sheet", None), "placeholder", "a placeholder sheet")._d["IsPlaceholder"] = True
    for view, at in ((section, (0.7, 1.4, 0)), (legend, (2.0, 1.4, 0))):
        add("Viewport", "Viewport", "Viewports", SheetId=eid(a101._d["id"]), ViewId=eid(view._d["id"]), point=at, OwnerViewId=eid(a101._d["id"]),
            Rotation=enum_value(DB + "ViewportRotation", "None"))
    if w.workshared:
        by = {}
        for el in list(w.elements.values()):
            if el._d["id"] not in w.traps and not el._d["is_type"]:
                by.setdefault(el._d["category"], []).append(el)
        for name in ("Doors", "Walls", "Rooms", "Views", "Sheets"):
            if len(by[name]) > 2:
                trap(by[name][1], "owned", "owned by Ana")
                trap(by[name][2], "stale", "changed in central")
    if w.view:
        found = [e for e in w.elements.values() if "ViewType" in e._d and w.view.lower() in ("%s %s" % (e._d.get("SheetNumber", ""), e._d["name"])).lower()]
        w.active = (found or [w.elements[w.active]])[0]._d["id"]
    if w.want_selection:
        w.selected = w.selection = [e._d["id"] for e in doors[:3]] + [walls[0]._d["id"]]


# --- .NET outside Revit: names that may be used but decide nothing --------------------------------------

EVENTS = ("Click", "Changed", "Checked", "Unchecked", "Closing", "Closed", "Loaded", "Rendered", "KeyDown", "KeyUp", "MouseDown", "MouseUp",
          "MouseMove", "DoubleClick", "GotFocus", "LostFocus", "Invoked", "MouseWheel", "Drop", "Scroll")


class Event(object):
    def __init__(self):
        self.calls = []

    def __iadd__(self, call):
        self.calls.append(call)
        return self

    def __isub__(self, call):
        if call in self.calls:
            self.calls.remove(call)
        return self

    def fire(self, sender, args=None):
        args = args or Soft("args")
        for call in list(self.calls):
            call(sender, args)
        return args


class Soft(object):
    """Something from Windows or .NET that is not Revit. It accepts everything, is empty, and is False."""

    def __init__(self, name):
        object.__setattr__(self, "_name", name)

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        value = Event() if name.endswith(EVENTS) else Soft(self._name + "." + name)
        object.__setattr__(self, name, value)
        return value

    def __call__(self, *args, **words):
        world.soft.add(self._name)
        return Soft(self._name + "()")

    def __getitem__(self, key):
        return Soft(self._name + "[]")

    def __setitem__(self, key, value):
        pass

    def __mro_entries__(self, bases):
        return (object,)

    __iter__ = lambda self: iter(())
    __len__ = lambda self: 0
    __bool__ = lambda self: False
    __str__ = lambda self: self._name
    __iadd__ = lambda self, other: self
    __eq__ = lambda self, other: isinstance(other, Soft) and other._name == self._name
    __hash__ = lambda self: hash(self._name)
    __or__ = lambda self, other: self
    __enter__ = lambda self: self
    __exit__ = lambda self, *error: None


class Items(NetList):
    Refresh = lambda self: None


class Control(Soft):
    """A WPF control: text, tick, list and events are real; the rest is Soft."""
    kind = "Control"

    def __init__(self, *_args):
        Soft.__init__(self, self.kind)
        put = functools.partial(object.__setattr__, self)
        for name, value in (("Text", ""), ("Content", ""), ("IsChecked", False), ("IsEnabled", True), ("Items", Items()), ("Children", Items()),
                            ("SelectedItems", Items()), ("SelectedIndex", -1), ("SelectedItem", None), ("SelectedValue", None), ("ItemsSource", None),
                            ("Value", 0.0), ("Maximum", 100.0), ("Target", None), ("IsDefault", False), ("IsCancel", False), ("Name", ""), ("Tag", None),
                            ("Password", ""), ("IsReadOnly", False)):
            put(name, value)
        world.controls.append(self)

    def rows(self):
        return list(self.ItemsSource if self.ItemsSource is not None else self.Items)

    def __setattr__(self, name, value):
        old = self.__dict__.get(name)
        object.__setattr__(self, name, value)
        if name == "Text" and old != value:
            self.TextChanged.fire(self)
        elif name in ("SelectedIndex", "SelectedItem") and old is not value and old != value:
            rows = self.rows()
            if name == "SelectedIndex":
                object.__setattr__(self, "SelectedItem", rows[value] if 0 <= value < len(rows) else None)
            else:
                object.__setattr__(self, "SelectedIndex", rows.index(value) if value in rows else -1)
            self.SelectionChanged.fire(self)
        elif name == "ItemsSource":
            object.__setattr__(self, "SelectedItem", None)
            object.__setattr__(self, "SelectedIndex", -1)

    __iter__ = lambda self: iter(self.rows())
    __bool__ = lambda self: True
    __eq__ = lambda self, other: self is other
    __hash__ = lambda self: id(self)

    def label(self):
        for one in world.controls:
            if one.Target is self:
                return str(one.Content)
        return str(self.Content or self.Name)

    def press(self):
        if self.kind in ("CheckBox", "RadioButton", "ToggleButton"):
            self.IsChecked = not self.IsChecked
            (self.Checked if self.IsChecked else self.Unchecked).fire(self)
        self.Click.fire(self)


KINDS = {}


def control(kind):
    if kind not in KINDS:
        KINDS[kind] = type(kind, (Control,), {"kind": kind})
    return KINDS[kind]


class WPFWindow(object):
    """pyRevit's WPFWindow: the names and handlers of the XAML are real, the drawing is not."""

    def __init__(self, xaml_source, literal_string=False, *_args, **_words):
        text = xaml_source
        if not literal_string:
            path = xaml_source if os.path.isabs(xaml_source) else os.path.join(os.path.dirname(world.script), xaml_source)
            with open(path, encoding="utf-8-sig") as handle:
                text = handle.read()
        self._begin()
        root = xml.fromstring(text.encode("utf-8"))
        self.__dict__["Title"] = root.attrib.get("Title", "")
        for node in root.iter():
            tag = str(node.tag).rsplit("}", 1)[-1]
            names = {k.rsplit("}", 1)[-1]: v for k, v in node.attrib.items()}
            handlers = {k: v for k, v in names.items() if k.endswith(EVENTS) and re.match(r"^\w+$", v)}
            if "Name" not in names and not handlers and tag not in ("Button", "TextBox", "CheckBox", "ComboBox"):
                continue
            one = control(tag)()
            for key, value in names.items():
                if key in ("Text", "Content", "Name") and not value.startswith("{"):
                    object.__setattr__(one, key, value)
                elif key in ("IsChecked", "IsDefault", "IsCancel", "IsEnabled", "IsReadOnly"):
                    object.__setattr__(one, key, value == "True")
            for event, handler in handlers.items():
                call = lambda sender, args, handler=handler: getattr(self, handler)(sender, args)
                getattr(one, event).calls.append(call)
            if "Name" in names:
                setattr(self, names["Name"], one)

    def _begin(self):
        self.__dict__.setdefault("_closed", False)
        self.__dict__["_first"] = len(world.controls)

    def __getattr__(self, name):
        if name.startswith("__") or name in ("_first", "_closed"):
            raise AttributeError(name)
        value = Event() if name.endswith(EVENTS) else Soft("window." + name)
        self.__dict__[name] = value
        return value

    def Close(self, *_args):
        if not self._closed:
            args = types.SimpleNamespace(Cancel=False)
            self.Closing.fire(self, args)
            if not args.Cancel:
                self._closed = True
                self.Closed.fire(self)

    def FindName(self, name):
        return self.__dict__.get(name)

    def show_dialog(self):
        drive(self)

    ShowDialog = show_dialog

    def show(self, modal=False):
        if modal:
            return drive(self)
        world.staying.append(self)              # the script goes on; the user meets the window after it has ended

    Show = show


def stay(window):
    """A window that stays open: the script has ended, and its clicks come outside Revit's turn (card 1)."""
    if not world.persistent:
        world.note("the window stays open and bundle.yaml has no 'engine: persistent: true': pyRevit can end the engine under it")
    if not world.selection:                         # the user selects something while the window is open
        world.selection = [n for n, e in world.elements.items() if e._d["category"] == "Doors" and not e._d["is_type"]][:3]
    parts = [c for c in world.controls[window._first:] if c.kind == "TextBlock"]
    texts = [str(c.Text) for c in parts]
    world.outside, close = True, window.Close
    window.__dict__["Close"] = lambda *a: None      # drive() must not close it before Revit had its turn
    try:
        drive(window)
        while world.events:                         # Revit's turn: it runs the events that were raised
            event = world.events.pop(0)
            world.outside = False
            event._d["handler"].Execute(world.uiapp)
            world.outside = True
        for one, before in zip(parts, texts):
            if str(one.Text) != before:
                world.tell("window", one.Text)
    finally:
        window.__dict__.pop("Close", None)
        close()
        world.outside = False


def drive(window):
    """What a user does with a window: fill it, press its main button, or close it."""
    window.Loaded.fire(window)
    window.ContentRendered.fire(window)
    if window._closed:
        return
    parts = world.controls[window._first:]
    buttons = [c for c in parts if c.kind == "Button" and c.Click.calls]
    title = str(window.__dict__.get("Title") or "window")
    texts = [str(c.Text) for c in parts if c.kind == "TextBlock" and c.Text]
    main = next((b for b in buttons if b.IsDefault), None)
    if main is None:
        rest = [b for b in buttons if not b.IsCancel and not re.search(r"cancel|close|abbrech", "%s %s" % (b.Name, b.Content), re.I)]
        main = rest[0] if len(rest) == 1 else next((b for b in rest if re.search(r"ok|run|apply|create|start", "%s %s" % (b.Name, b.Content), re.I)), None)
    for text in texts:
        world.tell("window", text)
    cancelled = world.ask("window: " + title)
    if cancelled or not buttons:
        return window.Close()
    if main is None:
        raise NotRehearsed("the window '%s': its main button is not marked IsDefault=\"True\"" % title)
    fields = [c for c in parts if c.kind == "TextBox" and not c.IsReadOnly]
    for one in fields + [c for c in parts if c.kind == "CheckBox"]:
        given = world.answer(one.label(), one.Name)
        if given is not None and one.kind == "TextBox":
            one.Text = given
        elif given is not None and one.IsChecked != (given.lower() in ("true", "yes", "1")):
            one.press()
    if main.IsEnabled and len(fields) == 1 and not fields[0].Text and world.answer(fields[0].label(), fields[0].Name) is None:
        fields[0].Text = "Rehearsal"
    for one in parts:
        if one.kind == "ComboBox" and one.SelectedItem is None and one.rows():
            one.SelectedIndex = 0
    if not main.IsEnabled:                                  # tick everything, then try a text in each empty box
        for one in [b for b in buttons if b is not main and not b.IsCancel and b.IsEnabled and "none" not in b.Name.lower()]:
            one.press()
            if main.IsEnabled or window._closed:
                break
    if not main.IsEnabled:
        for one in [f for f in fields if not f.Text]:
            one.Text = "Rehearsal"
            if main.IsEnabled:
                break
            one.Text = ""
    if window._closed:
        return
    if not main.IsEnabled:
        world.note("in '%s' the button '%s' stayed off; give an input with --type \"label=text\"" % (title, main.Content))
        return window.Close()
    main.press()
    if not window._closed:
        window.Close()


# --- pyRevit -------------------------------------------------------------------------------------------

class Module(types.ModuleType):
    """A module that says so when it does not have a name."""

    def __init__(self, name, missing=None, **values):
        types.ModuleType.__init__(self, name)
        self.__path__ = []
        self.__dict__.update(values)
        self.__dict__["_missing"] = missing

    def __getattr__(self, name):
        if name.startswith("__") or name == "_missing":
            raise AttributeError(name)
        if self._missing:
            return self._missing(name)
        raise NotRehearsed("%s.%s" % (self.__name__, name))


class ListItem(object):
    """pyRevit's TemplateListItem."""

    def __init__(self, orig_item, checked=False, checkable=True, name_attr=None):
        self.item, self.state, self.checkable, self._attr = orig_item, checked, checkable, name_attr

    @property
    def name(self):
        return getattr(self.item, self._attr) if self._attr else str(self.item)

    def __getattr__(self, name):
        if name in ("item", "_attr"):
            raise AttributeError(name)
        return getattr(self.item, name)

    def __str__(self):
        return str(self.name)

    unwrap = lambda self: self.item


def pyrevit_modules():
    w = world

    def alert(msg, title=None, sub_msg=None, expanded=None, footer="", ok=True, cancel=False, yes=False, no=False, retry=False,
              warn_icon=True, icon="", options=None, exitscript=False):
        w.tell("message", "%s %s" % (msg, sub_msg or ""))
        if options:
            if w.ask(msg):
                if exitscript:
                    raise SystemExit()
                return False
            return w.answer(msg) or options[0]
        if not any((cancel, yes, no, retry)):
            if exitscript:
                raise SystemExit()
            return True
        if w.ask(msg, soft=bool(no)):
            if exitscript:
                raise SystemExit()
            return False
        return True

    def leave_if(answer, exitscript):
        if exitscript and not answer:
            raise SystemExit()
        return answer

    class SelectFromList(object):
        @classmethod
        def show(cls, context, title="Select", multiselect=False, exitscript=False, name_attr=None, **_words):
            if w.ask("list: " + str(title)):
                return leave_if(None, exitscript)
            if isinstance(context, dict):
                context = next(iter(context.values()), [])
            items = [i.unwrap() if isinstance(i, ListItem) else i for i in context]
            wanted = w.answer(title)
            if wanted:
                items = [i for i in items if wanted.lower() in str(getattr(i, name_attr) if name_attr else i).lower()] or items
            if not items:
                return leave_if(None, exitscript)
            return items if multiselect else items[0]

    class CommandSwitchWindow(object):
        @classmethod
        def show(cls, context, message="Pick a command:", **_words):
            context = list(context)
            if w.ask(message) or not context:
                return None
            wanted = w.answer(message)
            found = [c for c in context if wanted and wanted.lower() in str(c).lower()]
            return found[0] if found else context[-1]           # the last one is the widest: "Whole model"

    def ask_for_string(default=None, prompt=None, title=None, **_words):
        if w.ask("text: %s" % (prompt or title or ""), soft=True):
            return None
        given = w.answer(prompt, title)
        return given if given is not None else default or "Rehearsal"

    def ask_for_one_item(items, default=None, prompt=None, title=None, **_words):
        return None if w.ask("item: %s" % (prompt or title)) else default or next(iter(items), None)

    class ProgressBar(object):
        def __init__(self, title="", cancellable=False, step=0, **_words):
            self.title, self.cancellable, self.cancelled, self._asked = title, cancellable, False, False

        def update_progress(self, new_value, max_value=1):
            if self.cancellable and not self._asked and new_value < max_value:
                self._asked = True
                self.cancelled = w.ask("progress bar: " + str(self.title), soft=True)

        def reset(self):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_error):
            pass

    def file_given(*_args, **_words):
        if w.ask("open a file"):
            return None
        if not w.file:
            raise NotRehearsed("a file to read: give one with --file <path>")
        return w.file

    def file_to_save(file_ext="txt", *_args, **_words):
        return None if w.ask("save a file") else os.path.join(w.folder, "saved." + str(file_ext or "txt").split("|")[0].strip("*."))

    def chosen(kind, keep=lambda e: True):
        def show(title="Select", button_name="Select", width=0, multiple=True, filterfunc=None, doc=None, **_words):
            if w.ask("list: " + str(title)):
                return None
            found = [e for e in w.elements.values() if isinstance(e, revit_type(full(kind))) and keep(e) and (not filterfunc or filterfunc(e))]
            return (found if multiple else found[0]) if found else None
        return show

    def ensure(test, words):
        def check(*_args, **options):
            if test():
                return True
            alert(words, exitscript=options.get("exitscript", False))
            return False
        return check

    def no_form(name):
        if name in db_check.FORMS_OK:
            raise NotRehearsed("forms." + name)
        raise AttributeError("module 'pyrevit.forms' has no attribute '%s'" % name)
    sheet = lambda e: type(e)._full == DB + "ViewSheet"
    forms = Module(
        "pyrevit.forms", no_form, alert=alert, SelectFromList=SelectFromList, CommandSwitchWindow=CommandSwitchWindow, WPFWindow=WPFWindow,
        ask_for_string=ask_for_string, ask_for_one_item=ask_for_one_item, ProgressBar=ProgressBar, TemplateListItem=ListItem,
        alert_ifnot=lambda condition, msg, *a, **k: None if condition else alert(msg, *a, **k),
        toast=lambda message, **k: w.tell("message", message), show_balloon=lambda header, text, *a, **k: w.tell("message", text),
        pick_file=file_given, pick_excel_file=file_given, save_file=file_to_save, save_excel_file=lambda *a, **k: file_to_save("xlsx"),
        pick_folder=lambda *a, **k: None if w.ask("choose a folder") else w.folder, WarningBar=ProgressBar,
        select_sheets=chosen("ViewSheet"), select_views=chosen("View", lambda e: not sheet(e) and not e._d["IsTemplate"]),
        select_viewtemplates=chosen("View", lambda e: e._d["IsTemplate"]), select_levels=chosen("Level"),
        select_schedules=chosen("ViewSchedule"),
        select_titleblocks=lambda *a, **k: None if w.ask("title block") else next(
            (eid(e._d["id"]) for e in w.elements.values() if e._d["category"] == "TitleBlocks" and e._d["is_type"]), None),
        check_workshared=ensure(lambda: w.workshared, "Model is not workshared."),
        check_selection=ensure(lambda: bool(w.selection), "At least one element must be selected."),
        check_modeldoc=ensure(lambda: True, ""), check_modelview=ensure(lambda: True, ""), check_graphicalview=ensure(lambda: True, ""),
        check_familydoc=ensure(lambda: False, "Active document must be a Family Editor document."))

    # revit
    def elements_of(items):
        items = [items] if isinstance(items, NetObject) else items or []
        return [i._d["number"] if "number" in i._d else i._d["id"] for i in items]

    class Selected(object):
        def __init__(self, items=None):
            self._ids = list(w.selection) if items is None else elements_of(items)

        elements = property(lambda self: [w.elements[n] for n in self._ids if n in w.elements])
        element_ids = property(lambda self: [eid(n) for n in self._ids])
        is_empty = property(lambda self: not self._ids)
        first = property(lambda self: (self.elements or [None])[0])
        last = property(lambda self: (self.elements or [None])[-1])
        __iter__ = lambda self: iter(self.elements)
        __len__ = lambda self: len(self._ids)
        __getitem__ = lambda self, i: self.elements[i]

        def set_to(self, items):
            self._ids = w.selection = elements_of(items)

        def append(self, items):
            self.set_to(self.elements + [w.elements[n] for n in elements_of(items)])

        def clear(self):
            self.set_to([])

        def include(self, kind):
            self._ids = [e._d["id"] for e in self.elements if isinstance(e, kind)]
            return self

    class Transaction(object):
        """As in pyRevit's source: a refused commit is silent, an error rolls back and goes on."""
        kind = "Transaction"

        def __init__(self, name=None, doc=None, *_args, **words):
            inside = self.kind == "Transaction" and (w.open and w.open[-1]._d["level"] != "TransactionGroup" or words.get("nested"))
            self._t = net("SubTransaction", w.doc) if inside else net(self.kind, w.doc, name or "pyRevit Transaction")
            self.committed = False
            if words.get("swallow_errors") and not inside:
                self._t._d["handler"] = types.SimpleNamespace(PreprocessFailures=lambda access: access.DeleteAllWarnings() or "Continue")

        def __enter__(self):
            self._t.Start()
            return self

        def end(self):
            return self._t.Commit()

        def __exit__(self, error, value, _trace):
            if error:
                if self._t._d["status"] == "Started":
                    self._t.RollBack()
                return False
            self.committed = str(self.end()) == "Committed"

        status = property(lambda self: self._t.GetStatus())
        name = property(lambda self: self._t.GetName())

    class TransactionGroup(Transaction):
        kind = "TransactionGroup"

        def __init__(self, name=None, doc=None, assimilate=True, *_args, **_words):
            Transaction.__init__(self, name)
            self._join = assimilate

        def end(self):
            return self._t.Assimilate() if self._join else self._t.Commit()

    class DryTransaction(Transaction):
        def end(self):
            return self._t.RollBack()

    def pick(many, message="", category_name=None, **_words):
        if w.ask("pick: " + str(message)):
            return None
        found = [e for e in w.elements.values() if e._d["category"] in ((category_name,) if category_name else ("Doors", "Walls")) and not e._d["is_type"]]
        return found if many else (found or [None])[0]

    def name_of_category(key):
        return key._name[4:] if isinstance(key, Enum) else str(key)
    query = Module("pyrevit.revit.query", get_name=lambda element, title_on_sheet=False: DOES[full("Element.Name")](element),
                   get_all_views=lambda doc=None, view_types=None, include_nongraphical=False: [
                       e for e in w.elements.values() if "ViewType" in e._d and not sheet(e) and not e._d["IsTemplate"]],
                   get_sheets=lambda include_placeholders=True, **_w: [e for e in w.elements.values() if sheet(e) and (
                       include_placeholders or not e._d["IsPlaceholder"])])
    revit = Module(
        "pyrevit.revit", doc=w.doc, uidoc=w.uidoc, docs=[w.doc], active_view=w.elements[w.active], query=query, Transaction=Transaction,
        TransactionGroup=TransactionGroup, DryTransaction=DryTransaction, get_selection=Selected, ElementSelection=Selected,
        pick_element=lambda message="", *a: pick(False, message), pick_elements=lambda message="", *a: pick(True, message),
        pick_element_by_category=lambda kind, message="": pick(False, message, name_of_category(kind)),
        pick_elements_by_category=lambda kind, message="": pick(True, message, name_of_category(kind)),
        pick_rectangle=lambda message="", *a: pick(True, message),
        pick_point=lambda message="": None if w.ask("pick: " + message) else xyz(10, 10))

    # script
    class Output(object):
        def __getattr__(self, name):
            if name.startswith("__"):
                raise AttributeError(name)
            return lambda *a, **k: None

        def print_md(self, text):
            w.tell("report", text)

        print_html = print_code = print_md

        def print_table(self, table_data, columns=None, title="", **_words):
            w.tell("report", "%s table with %d rows" % (title, len(table_data)))

        def linkify(self, ids, title=None):
            return title or "<%s>" % (ids if not isinstance(ids, list) else len(ids))

    class Logger(object):
        def __getattr__(self, name):
            if name.startswith("__"):
                raise AttributeError(name)
            shown = name in ("warning", "error", "critical", "success", "exception")
            return lambda text="", *args: w.tell("report", "%s: %s" % (name, str(text) % args if args else text)) if shown else None

    class Config(object):
        def get_option(self, name, default_value=None):
            return self.__dict__.get(name, default_value)

        def set_option(self, name, value):
            setattr(self, name, value)

    def leave(*_args):
        raise SystemExit()
    config = Config()
    output, logger = Output(), Logger()
    script = Module("pyrevit.script", exit=leave, get_output=lambda: output, get_logger=lambda *a: logger, get_config=lambda *a: config,
                    save_config=lambda: None, get_script_path=lambda: os.path.dirname(w.script), get_document_data_file=lambda *a, **k: os.path.join(
                        w.folder, "data.json"), get_bundle_file=lambda name: os.path.join(os.path.dirname(w.script), name),
                    get_envvar=lambda name: w.shared.get(name), set_envvar=lambda name, value: w.shared.update({name: value}),
                    get_instance_data_file=lambda *a, **k: os.path.join(w.folder, "instance.json"), toggle_icon=lambda *a, **k: None)
    host = types.SimpleNamespace(
        version=str(w.year), doc=w.doc, uidoc=w.uidoc, uiapp=w.uiapp, app=w.app, active_view=w.elements[w.active], username="Ajay", docs=[w.doc],
        is_newer_than=lambda v, or_equal=False: w.year >= int(v) if or_equal else w.year > int(v),
        is_older_than=lambda v: w.year < int(v), is_exactly=lambda v: w.year == int(v))
    bundle = os.path.join(os.path.dirname(w.script), "bundle.yaml")
    if os.path.isfile(bundle):
        with open(bundle, encoding="utf-8-sig") as handle:
            w.persistent = bool(re.search(r"(?m)^\s+persistent:\s*true\b", handle.read()))
    params = types.SimpleNamespace(engine_cfgs=types.SimpleNamespace(persistent=w.persistent), command_name=os.path.basename(os.path.dirname(w.script)), config_mode=False, debug_mode=False, command_path=os.path.dirname(w.script),
                                   executed_from_ui=True, first_load=False)
    for one in (Selected, Transaction, TransactionGroup, DryTransaction, ProgressBar, SelectFromList, CommandSwitchWindow, Config, ListItem):
        one.__name__ = one.__name__ if one.__name__.startswith("pyRevit ") else "pyRevit " + one.__name__
    spaces = {space: space_module(space) for space in w.api.spaces if space.startswith("Autodesk")}
    versions = types.SimpleNamespace(get_pyrevit_version=lambda: types.SimpleNamespace(get_formatted=lambda *a: "6.5.4 (rehearsal)"))
    out = dict(spaces)
    generic = dict(List=Generic(NetList), IList=Generic(NetList), ICollection=Generic(NetList), HashSet=Generic(NetSet), ISet=Generic(NetSet),
                   IEnumerable=Generic(NetList))
    out["pyrevit.framework"] = Module("pyrevit.framework", lambda name: soft("framework." + name), List=generic["List"])
    out["pyrevit.compat"] = Module("pyrevit.compat", get_elementid_value_func=lambda: lambda i: i._d["number"], PY3=False, IRONPY2=True)
    out.update({"pyrevit.forms": forms, "pyrevit.revit": revit, "pyrevit.script": script, "pyrevit.revit.query": query,
                "pyrevit.DB": spaces[DB[:-1]], "pyrevit.UI": spaces[UI[:-1]], "pyrevit.versionmgr": versions})
    revit.__dict__.update(DB=spaces[DB[:-1]], UI=spaces[UI[:-1]])
    out["pyrevit"] = Module("pyrevit", forms=forms, revit=revit, script=script, DB=spaces[DB[:-1]], UI=spaces[UI[:-1]], HOST_APP=host, EXEC_PARAMS=params,
                            framework=out["pyrevit.framework"], versionmgr=versions, compat=out["pyrevit.compat"], DOCS=host)

    class Reference(object):
        def __class_getitem__(cls, _kind):
            return cls

        def __init__(self, value=None):
            self.Value = value
    out["clr"] = Module("clr", AddReference=lambda *a: None, AddReferenceByName=lambda *a: None, AddReferenceToFileAndPath=lambda *a: None,
                        Reference=Reference, StrongBox=Reference, GetClrType=lambda kind: kind, ImportExtensions=lambda *a: None)

    class Guid(object):
        def __init__(self, text=None):
            self.value = uuid.UUID(text) if text else uuid.uuid4()
        NewGuid = classmethod(lambda cls: cls())
        ToString = __str__ = lambda self, *a: str(self.value)
        __eq__ = lambda self, other: isinstance(other, Guid) and other.value == self.value
        __hash__ = lambda self: hash(self.value)

    class NetEnum(object):
        Parse = staticmethod(lambda kind, text, *_a: enum_value(kind._full, text))
        ToObject = staticmethod(lambda kind, number: kind(number))
        IsDefined = staticmethod(lambda kind, value: str(value) in enum_names(kind._full))
        GetValues = staticmethod(lambda kind: [enum_value(kind._full, n) for n in enum_names(kind._full)])
        GetNames = staticmethod(lambda kind: enum_names(kind._full))
        GetName = staticmethod(lambda kind, value: str(value))
    def read_bytes(path):
        with open(path, "rb") as handle:
            return handle.read()

    def write_text(path, text, *_encoding):
        with open(path, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
    files = types.SimpleNamespace(ReadAllBytes=read_bytes, ReadAllText=lambda path, *a: read_bytes(path).decode("utf-8-sig"), Exists=os.path.isfile,
                                  WriteAllText=write_text, WriteAllBytes=lambda path, data: open(path, "wb").write(data) and None)
    utf8 = lambda *a: types.SimpleNamespace(GetString=lambda data: data.decode("utf-8"), GetBytes=lambda text: text.encode("utf-8"))
    out["System.IO"] = Module("System.IO", lambda name: soft("System.IO." + name), File=files,
                              Path=types.SimpleNamespace(Combine=os.path.join, GetFileName=os.path.basename, GetDirectoryName=os.path.dirname))
    out["System.Text"] = Module("System.Text", lambda name: soft("System.Text." + name), UTF8Encoding=utf8, Encoding=types.SimpleNamespace(UTF8=utf8()))
    call = lambda function=None, *more: function
    call_of = type("CallOf", (), {"__call__": staticmethod(call), "__getitem__": lambda self, key: call})()
    text_type = type("String", (str,), {"IsNullOrEmpty": staticmethod(lambda t: not t), "IsNullOrWhiteSpace": staticmethod(lambda t: not (t or "").strip()),
                                        "Empty": "", "Join": staticmethod(lambda sep, items: sep.join(map(str, items)))})
    system = dict(Double=float, Int32=int, Int64=int, Boolean=bool, String=text_type, Object=object, Guid=Guid, Action=call_of, Func=call_of, Enum=NetEnum,
                  EventHandler=call_of, Exception=Exception, Environment=types.SimpleNamespace(
                      GetFolderPath=lambda *a: w.folder, SpecialFolder=Soft("SpecialFolder"), NewLine="\r\n", UserName="Ajay", MachineName="PC"))
    out["System.Collections.Generic"] = Module("System.Collections.Generic", lambda name: soft("System.Collections.Generic." + name), **generic)
    out["System.Collections"] = Module("System.Collections", lambda name: soft("System.Collections." + name), Generic=out["System.Collections.Generic"])
    out["System"] = Module("System", lambda name: soft("System." + name), Collections=out["System.Collections"], IO=out["System.IO"], Text=out["System.Text"],
                           **system)
    return out


def space_module(space):
    def find(name):
        if space + "." + name in world.api.blocks:
            return revit_type(space + "." + name)
        if space + "." + name in world.api.spaces:
            return space_module(space + "." + name)
        raise AttributeError("module '%s' has no attribute '%s'" % (space, name))
    made = Module(space, find)
    made.__dict__["__all__"] = [n.rsplit(".", 1)[1] for n in world.api.blocks if n.rpartition(".")[0] == space
                                and world.api.life(n)[0] & world.bit]
    return made


def soft(name):
    kind = name.rsplit(".", 1)[-1]
    if kind in ("TextBox", "CheckBox", "ComboBox", "Label", "Button", "ListBox", "TextBlock", "RadioButton", "StackPanel", "ListView", "DataGrid",
                "PasswordBox", "ListBoxItem", "ComboBoxItem", "Grid", "WrapPanel", "DockPanel", "Border", "Slider"):
        return control(kind)
    return Soft(name)


def ignored(answer, line):
    """The script calls parameter.Set(...) and does not look at the answer."""
    if answer is False and world.refused_set:
        world.ignored.append((line,) + world.refused_set)
    world.refused_set = None
    return answer


# --- running a script ----------------------------------------------------------------------------------

def division(a, b):
    """Python 2: 7 / 2 is 3 for whole numbers."""
    return a // b if type(a) is int and type(b) is int else a / b


METHODS = {"iteritems", "itervalues", "iterkeys", "has_key", "items", "keys", "values", "next", "sort", "decode", "encode"}


def old_order(value):
    """Python 2 can sort None, numbers and text together, in that order."""
    return (0, 0) if value is None else (1, value) if isinstance(value, (int, float)) else (2, value) if isinstance(value, str) else (3, value)


LOOP_NAMES = set()


def old_message(one):
    """error.message, which every exception has in Python 2."""
    if isinstance(one, BaseException) and not hasattr(one, "message"):
        return str(one)
    return one.message


# names that modules lost in Python 3; they are there while a script runs
OLD_PARTS = {"itertools": dict(izip=zip, imap=map, ifilter=filter, izip_longest=itertools.zip_longest),
             "sys": dict(maxint=2 ** 31 - 1),
             "string": dict(zfill=lambda s, n: str(s).zfill(n), uppercase=string.ascii_uppercase, lowercase=string.ascii_lowercase, letters=string.ascii_letters,
                            join=lambda items, sep=" ": sep.join(items), split=lambda s, *a: s.split(*a), replace=lambda s, *a: s.replace(*a),
                            strip=lambda s: s.strip(), upper=lambda s: s.upper(), lower=lambda s: s.lower())}


def old_parts(add):
    for name, parts in OLD_PARTS.items():
        for part, value in parts.items():
            if add:
                setattr(sys.modules[name], part, value)
            elif hasattr(sys.modules[name], part):
                delattr(sys.modules[name], part)


def old_cmp(a, b):
    try:
        return (a > b) - (a < b)
    except TypeError:
        return (old_order(a) > old_order(b)) - (old_order(a) < old_order(b))


def ordered(function, items, **words):
    compare = words.pop("cmp", None)
    if compare:
        words["key"] = functools.cmp_to_key(compare)
    try:
        return function(items, **words)
    except TypeError:
        key = words.pop("key", None)
        return function(items, key=lambda v: old_order(key(v) if key else v), **words)


def old_call(one, name, *args, **words):
    """A method that dicts, lists, text and generators have in Python 2."""
    if isinstance(one, dict) and name in ("iteritems", "itervalues", "iterkeys", "has_key", "items", "keys", "values"):
        if name == "has_key":
            return args[0] in one
        return iter(getattr(one, name[4:])()) if name.startswith("iter") else list(getattr(one, name)())
    if name == "sort" and isinstance(one, list):
        words.update(zip(("cmp", "key", "reverse"), args))
        one[:] = ordered(sorted, one, **words)
        return None
    if name == "next" and not hasattr(one, "next"):
        return next(one)
    if isinstance(one, str) and name in ("decode", "encode"):
        return one
    return getattr(one, name)(*args, **words)


class Old(ast.NodeTransformer):
    """What the same code means in IronPython 2.7."""

    def __init__(self, divide):
        self.divide = divide

    def visit_BinOp(self, node):
        self.generic_visit(node)
        if not isinstance(node.op, ast.Div) or not self.divide:
            return node
        return ast.copy_location(ast.Call(ast.Name("db_division", ast.Load()), [node.left, node.right], []), node)

    def visit_Attribute(self, node):
        self.generic_visit(node)
        if node.attr == "message" and isinstance(node.ctx, ast.Load):
            return ast.copy_location(ast.Call(ast.Name("db_message", ast.Load()), [node.value], []), node)
        return node

    def visit_ListComp(self, node):                     # Python 2 keeps the variable of a list comprehension
        self.generic_visit(node)
        LOOP_NAMES.update(n.id for one in node.generators for n in ast.walk(one.target) if isinstance(n, ast.Name))
        return node

    def visit_AugAssign(self, node):
        self.generic_visit(node)
        if not isinstance(node.op, ast.Div) or not self.divide:
            return node
        now = copy.deepcopy(node.target)
        for one in ast.walk(now):
            if hasattr(one, "ctx"):
                one.ctx = ast.Load()
        value = ast.Call(ast.Name("db_division", ast.Load()), [now, node.value], [])
        return ast.copy_location(ast.Assign([node.target], value), node)

    def visit_Call(self, node):
        self.generic_visit(node)
        if isinstance(node.func, ast.Attribute) and node.func.attr in METHODS and not any(k.arg is None for k in node.keywords):
            return ast.copy_location(ast.Call(ast.Name("db_call", ast.Load()), [node.func.value, ast.Constant(node.func.attr)] + node.args,
                                              node.keywords), node)
        return node


class Ignored(ast.NodeTransformer):
    """parameter.Set(value) on a line of its own: nobody reads whether Revit took it."""

    def visit_Expr(self, node):
        self.generic_visit(node)
        if isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Attribute) and node.value.func.attr == "Set":
            node.value = ast.copy_location(ast.Call(ast.Name("db_ignored", ast.Load()), [node.value, ast.Constant(node.lineno)], []), node.value)
        return node


def compiled(text, path):
    """(code, the names it runs with)"""
    tree = db_api.python_tree(text)
    new = db_api.python_3(text)
    if not new:
        tree = Old(not re.search(r"(?m)^from __future__ import .*division", text)).visit(tree)
    tree = ast.fix_missing_locations(Ignored().visit(tree))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        code = compile(tree, path, "exec", dont_inherit=True)
    return code, dict({} if new else OLD_NAMES, db_ignored=ignored)


def old_open(path, mode="r", *_more, **words):
    """Python 2 reads and writes text in 'rb' and 'wb' too."""
    if "b" in mode:
        words.update(newline="")
    words.setdefault("encoding", "utf-8")
    words.setdefault("errors", "replace")
    return io.open(path, mode.replace("b", "").replace("U", "") or "r", **words)


def old_print(target, *values):
    print(*values, file=target)


OLD_NAMES = {"db_division": division, "db_call": old_call, "db_print": old_print, "db_message": old_message, "unicode": str, "basestring": str, "long": int, "xrange": range, "unichr": chr,
             "map": lambda *a: list(builtins.map(*a)), "filter": lambda *a: list(builtins.filter(*a)), "zip": lambda *a: list(builtins.zip(*a)),
             "range": lambda *a: list(builtins.range(*a)), "reduce": functools.reduce, "raw_input": lambda *a: "", "open": old_open, "file": old_open,
             "cmp": old_cmp, "sorted": lambda items, cmp=None, **k: ordered(sorted, items, **(dict(k, cmp=cmp) if cmp else k)),
             "execfile": lambda *a: None}
# modules with another name in Python 3
OLD_MODULES = {"StringIO": "io", "cStringIO": "io", "ConfigParser": "configparser", "cPickle": "pickle", "Queue": "queue", "urllib2": "urllib.request",
               "urlparse": "urllib.parse", "httplib": "http.client", "HTMLParser": "html.parser", "__builtin__": "builtins"}
# errors that come from Python 3 or from a missing module, not from the script
NOT_ITS_FAULT = re.compile(r"No module named|cannot import name|'(dict|str|list|bytes|set|tuple|int|float|dict_\w+|generator|module)' object has no attribute"
                           r"|not supported between instances|bytes-like object|not bytes|not \"bytes\"|is not an iterator|dictionary changed size"
                           r"|Soft\b|codec can't|SimpleNamespace|NetEnum|NetList|NetSet|'pyRevit |module '(?!pyrevit|Autodesk)[\w.]+' has no")


class Finder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """The modules of the run: the stand-ins, and the tool's own files (read as IronPython 2.7 reads them)."""

    def __init__(self, modules, folders):
        self.modules, self.folders, self.files = modules, folders, {}

    def find_spec(self, name, path=None, target=None):
        if name in OLD_MODULES and name not in self.modules:
            self.modules[name] = Module(name, **{k: v for k, v in vars(importlib.import_module(OLD_MODULES[name])).items() if not k.startswith("__")})
        if name in self.modules or name.split(".")[0] in ("System", "Microsoft", "wpf") or name.startswith("pyrevit."):
            return importlib.util.spec_from_loader(name, self, is_package=True)
        for folder in self.folders:
            for file in (os.path.join(folder, *name.split(".")) + ".py", os.path.join(folder, *(name.split(".") + ["__init__.py"]))):
                if os.path.isfile(file):
                    self.files[name] = file
                    spec = importlib.util.spec_from_loader(name, self, origin=file, is_package=file.endswith("__init__.py"))
                    return spec
        return None

    def create_module(self, spec):
        name = spec.name
        if name in self.files:
            return None
        if name in self.modules:
            return self.modules[name] if isinstance(self.modules[name], types.ModuleType) else Module(name, **vars(self.modules[name]))
        if name.startswith("pyrevit."):
            return Module(name)
        return Module(name, lambda one: soft(name + "." + one))

    def exec_module(self, module):
        file = self.files.get(module.__name__)
        if file:
            module.__file__ = file
            with open(file, encoding="utf-8-sig") as handle:
                text = handle.read()
            code, names = compiled(text, file)
            module.__dict__.update(names)
            exec(code, module.__dict__)


class Printed(object):
    """What the script prints, told to the user line by line."""
    encoding = "utf-8"

    def __init__(self):
        self.line = ""

    def write(self, text):
        self.line += str(text)
        while "\n" in self.line:
            line, self.line = self.line.split("\n", 1)
            world.tell("report", line)

    def end(self):
        world.tell("report", self.line)
        self.line = ""

    flush = lambda self: None
    isatty = lambda self: False


def folders_of(path):
    """The folders pyRevit puts on the path: the bundle, and lib of every folder above up to the extension."""
    here = os.path.dirname(os.path.abspath(path))
    out = [here]
    while True:
        lib = os.path.join(here, "lib")
        if os.path.isdir(lib):
            out.append(lib)
        up = os.path.dirname(here)
        if here.endswith(".extension") or up == here:
            out.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "pyrevit"))    # db*.py of this skill
            return out
        here = up


hooked = False
LIMIT = 20              # seconds for one run
guarded = None          # the temporary folder of the run in progress
STARTS = ("subprocess.", "os.system", "os.exec", "os.posix_spawn", "os.spawn", "os.startfile", "os.fork", "os.kill", "ctypes.", "socket.connect",
          "socket.bind", "socket.getaddrinfo", "urllib.", "webbrowser.", "winreg.", "smtplib.", "ftplib.")
CHANGES = ("os.remove", "os.rename", "os.rmdir", "os.mkdir", "os.truncate", "os.link", "os.symlink", "os.chmod", "os.chown", "shutil.")


def guard(event, args):
    """While a script is rehearsed it may read files, and write only in its temporary folder. Not a sandbox."""
    if guarded is None:
        return
    if event.startswith(STARTS):
        raise NotRehearsed("other programs, the network or Windows itself (%s)" % event)
    writes = event == "open" and (isinstance(args[1], str) and set(args[1]) & set("wax+") or not isinstance(args[1], str) and (args[2] or 0) & 3)
    if (writes or event.startswith(CHANGES)) and isinstance(args[0], (str, bytes, os.PathLike)):
        inside = os.path.realpath(guarded)
        for one in args[:2] if event in ("os.rename", "os.link", "shutil.move", "shutil.copyfile") else args[:1]:
            if isinstance(one, (str, bytes, os.PathLike)) and not os.path.realpath(os.fsdecode(one)).startswith(inside + os.sep) \
                    and os.path.realpath(os.fsdecode(one)) != inside:
                raise NotRehearsed("changing files outside its own folder (%s)" % os.fsdecode(one))


def play(this_world, path, rounds=1):
    """Run the script in this world. Returns (state before, [state after each round], error or None)."""
    global world, guarded, hooked
    if not hooked:
        sys.addaudithook(guard)
        hooked = True
    world = this_world
    world.script = os.path.abspath(path)
    with open(path, encoding="utf-8-sig", errors="replace") as handle:
        code, names = compiled(handle.read(), world.script)
    build()
    before, after, problem = world.state(), [], None
    kept_modules, kept_env, kept_path = dict(sys.modules), dict(os.environ), list(sys.path)
    with tempfile.TemporaryDirectory() as folder:
        world.folder = folder
        kept_temp, tempfile.tempdir = tempfile.tempdir, folder
        os.environ.update(dict.fromkeys(("APPDATA", "LOCALAPPDATA", "HOME", "USERPROFILE", "TEMP", "TMP"), folder))           # remembered values stay in the rehearsal
        world.modules = pyrevit_modules()
        finder = Finder(world.modules, folders_of(path))
        sys.meta_path.insert(0, finder)
        out = Printed()
        kept_out = sys.stdout, sys.stderr

        def too_long():
            this_world.late = True
            _thread.interrupt_main()
        clock = threading.Timer(LIMIT, too_long)
        clock.daemon = True
        clock.start()
        kept_cache, sys.dont_write_bytecode = sys.dont_write_bytecode, True
        old_parts(True)
        try:
            for _round in range(rounds):
                for name in list(sys.modules):
                    if name not in kept_modules or name.split(".")[0] in ("pyrevit", "clr", "System"):
                        del sys.modules[name]
                sys.stdout = sys.stderr = out
                space = dict(names, __name__="__main__", __file__=world.script, __revit__=world.uiapp, __builtins__=builtins,
                             __commandpath__=os.path.dirname(world.script), __shiftclick__=False, __forceddebugmode__=False)
                guarded = folder
                try:
                    exec(code, space)
                except SystemExit:
                    pass
                except BaseException:
                    guarded = None
                    raise
                try:
                    while world.staying:
                        stay(world.staying.pop(0))
                finally:
                    out.end()
                    guarded = None
                sys.stdout, sys.stderr = kept_out
                after.append(world.state())
        except NotRehearsed as stop:
            problem = stop
        except KeyboardInterrupt as error:
            if not this_world.late:
                raise
            problem = NotRehearsed("an end: it was still running after %d seconds" % LIMIT).with_traceback(error.__traceback__)
        except Exception as error:
            problem = error
            lost = re.match(r"name '(\w+)' is not defined", str(error))
            if NOT_ITS_FAULT.search(str(error)) or lost and lost.group(1) in LOOP_NAMES:
                problem = NotRehearsed("something that is Python 2, .NET or a module here, or a fault in the script: %s" % error).with_traceback(error.__traceback__)
        finally:
            clock.cancel()
            guarded = None
            tempfile.tempdir, sys.dont_write_bytecode = kept_temp, kept_cache
            old_parts(False)
            sys.stdout, sys.stderr = kept_out
            sys.meta_path.remove(finder)
            for name in list(sys.modules):
                if name not in kept_modules:
                    del sys.modules[name]
            sys.modules.update(kept_modules)
            os.environ.clear()
            os.environ.update(kept_env)
            sys.path[:] = kept_path
    problem = world.stop or problem
    if not after or problem:
        after.append(world.state())
    return before, after, problem
