# -*- coding: utf-8 -*-
"""Helpers shared by every button in this extension. From db.Addin Builder.

Keep differences between Revit years here, in one place, and call these from the scripts.
It also reports where the script is running (Revit year, pyRevit version, Python engine).
Engine: IronPython 2.7 (pyRevit default).
"""
import re
import sys

import clr
from System import Double

from pyrevit import HOST_APP, DB


def id_value(element_id):
    """Element id as a number, in any Revit year."""
    if HOST_APP.is_newer_than(2023):
        return element_id.Value
    return element_id.IntegerValue


def length_unit(doc):
    """The length unit this project displays (mm, m, feet and inches ...)."""
    return doc.GetUnits().GetFormatOptions(DB.SpecTypeId.Length).GetUnitTypeId()


def to_internal_length(doc, value):
    """A number typed in project units -> Revit's internal feet."""
    return DB.UnitUtils.ConvertToInternalUnits(float(value), length_unit(doc))


def parse_value(doc, spec, text):
    """Text for any measured value (a length, an area, an angle...) -> Revit's internal number, or None.
    spec says what kind of measure it is: DB.SpecTypeId.Length, or param.Definition.GetDataType()
    for a parameter (Revit 2022 and later). Revit does the parsing, so the project's units and
    number format are respected."""
    parsed = clr.Reference[Double]()
    if DB.UnitFormatUtils.TryParse(doc.GetUnits(), spec, text, parsed):
        return parsed.Value
    return None


def parse_length(doc, text):
    """Text the user typed (1500, 1,5 m, 3' 6") -> Revit's internal feet, or None if not a length."""
    return parse_value(doc, DB.SpecTypeId.Length, text)


def from_internal_length(doc, internal_feet):
    """Revit's internal feet -> a number in project units."""
    return DB.UnitUtils.ConvertFromInternalUnits(internal_feet, length_unit(doc))


def format_length(doc, internal_feet):
    """Revit's internal feet -> text exactly as the project shows it."""
    return DB.UnitFormatUtils.Format(doc.GetUnits(), DB.SpecTypeId.Length, internal_feet, False)


def model_key(doc):
    """One name for the model, the same for every user and every local copy.

    Cloud model: its cloud path. Workshared model: the central model's path, because each user's
    local copy has its own file path. Otherwise the file path, or the title of an unsaved model.
    Use it to record where data came from (the CSV round trip) and to compare it later.
    """
    try:
        if doc.IsModelInCloud:
            return DB.ModelPathUtils.ConvertModelPathToUserVisiblePath(doc.GetCloudModelPath())
        if doc.IsWorkshared:
            central = doc.GetWorksharingCentralModelPath()
            if central is not None:
                return DB.ModelPathUtils.ConvertModelPathToUserVisiblePath(central)
    except Exception:
        pass
    return doc.PathName or doc.Title


def name_of(element):
    """The name of any element. element.Name cannot be read in IronPython on types, rooms and some other
    classes (AttributeError: Name); this works on all of them. On a room it gives "Office 1.01", name and
    number: use room_name(room) to search or change the name."""
    return DB.Element.Name.GetValue(element)


def room_name(room):
    """The name of a room without its number."""
    param = room.get_Parameter(DB.BuiltInParameter.ROOM_NAME)
    return (param.AsString() or u"") if param else u""


def find_param(element, key):
    """A parameter by BuiltInParameter or by name.

    Use a BuiltInParameter for Revit's own parameters (Mark, Comments, Level...): it works in every
    Revit language. A name works only for project and shared parameters, or in the language it was
    written in, because Revit translates the names of its own parameters. Returns None if not found.
    """
    if isinstance(key, DB.BuiltInParameter):
        return element.get_Parameter(key)
    return element.LookupParameter(key)


# --- Where is this running? ------------------------------------------------------------------
# The reference setup of these starters. In any other setup the result ends with one line naming
# the setup, so a user who reports a problem sends the three facts that matter.
REFERENCE_REVIT = (2024,)
REFERENCE_PYREVIT = ((6, 5),)        # major, minor
REFERENCE_ENGINE = ("IronPython", 2, 7)


def engine_name():
    """'IronPython' or 'CPython', without importing pyRevit (its flags differ between releases).
    Not sys.platform: that is "cli" in IronPython 2.7 and "win32" in IronPython 3.4."""
    return "IronPython" if ".net" in sys.version.lower() or sys.platform == "cli" else "CPython"


def version_pair(text):
    """'6.5.4.26228+1146' -> (6, 5). None when the text does not start with two numbers."""
    found = re.match(r"\D*(\d+)\.(\d+)", text or "")
    return (int(found.group(1)), int(found.group(2))) if found else None


def environment():
    """Revit year, pyRevit version and Python engine of this run. Never raises: a value that cannot
    be read is None or empty text."""
    try:
        revit_year = int(HOST_APP.version)
    except Exception:
        revit_year = None
    try:
        from pyrevit import versionmgr
        pyrevit_version = str(versionmgr.get_pyrevit_version().get_formatted())
    except Exception:
        pyrevit_version = ""
    return {"revit": revit_year, "pyrevit": pyrevit_version, "engine": engine_name(),
            "python": "{}.{}.{}".format(*sys.version_info[:3])}


def environment_text(env=None):
    """One line to copy into a bug report: 'Revit 2024 | pyRevit 6.5.4.26228+1146 | IronPython 2.7.12'."""
    env = env or environment()
    return "Revit {} | pyRevit {} | {} {}".format(
        env["revit"] or "?", env["pyrevit"] or "?", env["engine"], env["python"])


def differences(env=None):
    """What differs from the reference setup. Empty list: nothing differs."""
    env = env or environment()
    parts = []
    if env["revit"] not in REFERENCE_REVIT:
        parts.append("Revit {}".format(env["revit"] or "(year not read)"))
    if version_pair(env["pyrevit"]) not in REFERENCE_PYREVIT:
        parts.append("pyRevit {}".format(env["pyrevit"] or "(version not read)"))
    python = tuple(int(n) for n in env["python"].split(".")[:2])
    if (env["engine"],) + python != REFERENCE_ENGINE:
        parts.append("{} {}".format(env["engine"], env["python"]))
    return parts


def environment_note(env=None):
    """A line for the end of a result that names this setup, or '' in the reference setup."""
    env = env or environment()
    if not differences(env):
        return ""
    return "Running in {}. If a result looks wrong, send this line with it.".format(environment_text(env))
