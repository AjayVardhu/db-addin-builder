# -*- coding: utf-8 -*-
"""Helpers shared by every button in this extension. From db.Addin Builder.

Keep differences between Revit years here, in one place, and call these from the scripts.
Engine: IronPython 2.7 (pyRevit default).
"""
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


def find_param(element, key):
    """A parameter by BuiltInParameter or by name.

    Use a BuiltInParameter for Revit's own parameters (Mark, Comments, Level...): it works in every
    Revit language. A name works only for project and shared parameters, or in the language it was
    written in, because Revit translates the names of its own parameters. Returns None if not found.
    """
    if isinstance(key, DB.BuiltInParameter):
        return element.get_Parameter(key)
    return element.LookupParameter(key)
