# Card 3 - Project units, never internal feet

**Status:** pyRevit: Ran in Revit 2024 (metric and imperial projects, typed input parsed by Revit). C#: Compiles 2021-2027, not run. Other years from docs. Same calls from Revit 2021 onward.

## Symptom

The user types 100 expecting millimetres and the element moves 100 feet (30 metres). Or a dialog shows `3.28083989501312` for a 1000 mm wall. Or the tool is right in a metric project and wrong in an imperial one.

## Why

Revit stores every length in decimal feet, area in square feet, angles in radians. What the user sees depends on Project Units, which differ per project.

## Wrong code AI usually writes

```csharp
double offset = double.Parse(OffsetBox.Text);            // treated as feet
double mm = param.AsDouble() * 304.8;                    // hard-coded, assumes mm project
```

Also wrong: `DisplayUnitType` and `UnitType`. They were removed in Revit 2022, so code using them fails in every current release.

## Right pattern - C#

```csharp
Units units = doc.GetUnits();
ForgeTypeId lengthUnit = units.GetFormatOptions(SpecTypeId.Length).GetUnitTypeId();

// User typed a number in project units -> internal
double internalFeet = UnitUtils.ConvertToInternalUnits(userValue, lengthUnit);

// Internal -> number in project units
double shown = UnitUtils.ConvertFromInternalUnits(internalFeet, lengthUnit);

// Best for display: Revit formats it exactly as the project does (rounding, symbol, feet-inches)
string label = UnitFormatUtils.Format(units, SpecTypeId.Length, internalFeet, false);

// Best for input: Revit parses what the user typed, including 5' 6" or 1500 mm
if (!UnitFormatUtils.TryParse(units, SpecTypeId.Length, OffsetBox.Text, out double parsed))
{
    // show: "Enter a length, for example 1500"
}
```

For a parameter, take the spec from the parameter itself instead of assuming length:

```csharp
ForgeTypeId spec = param.Definition.GetDataType();
string text = param.AsValueString();          // already formatted in project units
```

## Right pattern - pyRevit

```python
from pyrevit import revit, DB

doc = revit.doc
units = doc.GetUnits()
length_unit = units.GetFormatOptions(DB.SpecTypeId.Length).GetUnitTypeId()

# Best for input (IronPython engine): let Revit parse what the user typed.
import clr
from System import Double

parsed = clr.Reference[Double]()
if DB.UnitFormatUtils.TryParse(units, DB.SpecTypeId.Length, user_text, parsed):
    internal_feet = parsed.Value
else:
    pass  # show: "Enter a length, for example 1500"

# Only when the value is already a plain number in project units:
internal_feet = DB.UnitUtils.ConvertToInternalUnits(number, length_unit)

# Display: text exactly as the project shows lengths
label = DB.UnitFormatUtils.Format(units, DB.SpecTypeId.Length, internal_feet, False)
```

Do not call `float(user_text)` on what the user typed: it fails on `1,5` and on `3' 6"`.

Rules that go with it:

- `Format(..., false)` applies the project's rounding, so it can differ from the value actually used. Seen in Revit 2024: 900 mm in a feet-and-inches project was reported as `2' - 11 1/2"` while the element moved `2' 11 111/256"`. When the result report states what was moved or set, say the figure is rounded as the project displays it.
- Put the unit next to every numeric field: "Offset (mm)". Build that label from the project's unit, not a fixed string.
- Parse numbers with the user's culture in mind. `1,5` is one and a half in many locales.
- Fixed real-world values in code (a 50 mm tolerance) are converted once with `UnitTypeId.Millimeters`, never with a typed-in factor.
- `param.Definition.GetDataType()` needs Revit 2022 or later; everything else on this card works from 2021. Revit 2020 and older need the legacy units calls: see references/version-matrix.md.

## Sources

- `Document.GetUnits`, `Units.GetFormatOptions`, `FormatOptions.GetUnitTypeId`; `UnitUtils.ConvertToInternalUnits` and `ConvertFromInternalUnits`; `UnitFormatUtils.Format` and `TryParse`; `SpecTypeId`, `UnitTypeId` (API reference 2026).
- The units API change in Revit 2021 and the removal of `DisplayUnitType` in 2022: references/version-matrix.md and its sources.

## Verify (2 minutes)

1. In a metric project, enter 1000 in the tool. Measure in Revit: the change is 1000 mm.
2. Manage > Project Units > Length: switch to feet and fractional inches. Reopen the tool. Labels and shown values follow the new format, and entering `3' 0"` works.
