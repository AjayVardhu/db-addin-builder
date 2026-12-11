# Revit version matrix

**Status:** From docs (checked 27 November 2026 against the Revit 2026 and 2027 API "What's New" pages and the pyRevit source). Rows marked (verify) should be confirmed in the Revit API "What's New" page or an API diff for that year before relying on them.

Use this file whenever the supported Revit years are known, or when the user says "any version". To move an existing tool into Revit 2025, 2026 or 2027, continue with references/migration.md: what each of those years changes, what to do, and the source of each fact.

## What changed, by year

| Revit | Add-in runtime | Changes that break or alter add-in code |
|---|---|---|
| 2020 and older | .NET Framework 4.7.2 / 4.8 | Old units API only (`DisplayUnitType`, `UnitType`). Outside this skill's supported range; see "Older than 2021" below. |
| 2021 | .NET Framework 4.8 | New units API arrives: `ForgeTypeId`, `SpecTypeId`, `UnitTypeId`. Old units API still works but is deprecated. |
| 2022 | .NET Framework 4.8 | Old units API removed. `ParameterType` deprecated; data types become `ForgeTypeId` (`Definition.GetDataType()`). |
| 2023 | .NET Framework 4.8 | `ParameterType` no longer usable: the Revit 2023 API makes it internal ([Autodesk forum](https://forums.autodesk.com/t5/revit-api-forum/add-parameter-on-family-not-working-in-revit-2023/m-p/13234868)). |
| 2024 | .NET Framework 4.8 | `ElementId` becomes 64-bit: use `.Value` and the `long` constructor; `IntegerValue` deprecated. Dark theme and `UIThemeManager` added. `BuiltInParameterGroup` deprecated in favour of `GroupTypeId`. |
| 2025 | .NET 8 | First release off .NET Framework: new project style, different dependency loading. `BuiltInParameterGroup` removed; use `GroupTypeId` ([Autodesk forum](https://forums.autodesk.com/t5/revit-api-forum/builtinparametergroup-is-not-found-in-revit-api-2025/td-p/12747852)). |
| 2026 | .NET 8 at release; .NET 10 from the 2026.5 update (the 2025.5 update does the same for 2025) | `ElementId.IntegerValue` and the `int` constructor removed: code that still uses them does not compile or run here. First add-in dependency isolation settings in the manifest (`UseRevitContext`, `ContextName`). |
| 2027 | .NET 10 | The all-users add-in folder moves from `C:\ProgramData\Autodesk\Revit\Addins\<year>` to `C:\Program Files\Autodesk\Revit\Addins\<year>`; the per-user folder is unchanged. More manifest isolation settings (shared assemblies, dependencies between add-ins). |

## How to write for more than one year

1. Ask or detect the lowest and highest year to support. If the user says "all versions", use 2021 to the newest and say so.
2. Write against members that exist in every supported year. Most of the API used by the rule cards (transactions, failures, worksharing, ExternalEvent, collectors) is unchanged from 2021 to 2027.
3. Where a member differs, put the difference in ONE small compatibility helper and call the helper everywhere else:
   - C#: `#if` blocks keyed on a per-year build constant, in a single `Compat.cs`.
   - pyRevit: a branch on the running version, in one function in `lib/`.
4. C# needs one build per runtime family at least (4.8, 8, 10) and normally one per year. A pyRevit script is one file for all years, but still needs the helper.
5. Never offer one compiled DLL for both a .NET Framework year and a .NET 8 or 10 year.

## The known branch points

| Topic | 2021 - 2023 | 2024 and later |
|---|---|---|
| Element id as a number | `id.IntegerValue` | `id.Value` (the only one from 2026) |
| Build an id from a number | `new ElementId(int)` | `new ElementId(long)` |
| Ribbon icons | light theme only | check `UIThemeManager.CurrentTheme`, supply dark icons |
| Parameter group | `BuiltInParameterGroup` | `GroupTypeId` |

| Topic | 2021 | 2022 and later |
|---|---|---|
| Parameter data type | `Definition.ParameterType` | `Definition.GetDataType()` |

Units (`SpecTypeId`, `UnitUtils.ConvertToInternalUnits`, `UnitFormatUtils`) use the same calls from 2021 onward.

## pyRevit: branch on the running version

```python
from pyrevit import HOST_APP

def id_value(element_id):
    """Element id as a number in any Revit year."""
    if HOST_APP.is_newer_than(2023):
        return element_id.Value
    return element_id.IntegerValue
```

`HOST_APP.version` is text (`"2024"`), not a number. Never compare it with a number: in IronPython 2.7 `HOST_APP.version >= 2024` is always true and raises no error. Use `HOST_APP.is_newer_than(2023)` / `HOST_APP.is_older_than(2024)`, or `int(HOST_APP.version)`. Keep such helpers in the extension's `lib/` folder.

## Older than 2021

Autodesk supports the current release and the three before it. For 2020 and older, units need the legacy calls (`UnitUtils.ConvertToInternalUnits(value, DisplayUnitType.DUT_MILLIMETERS)`, `doc.GetUnits().GetFormatOptions(UnitType.UT_Length).DisplayUnits`). Provide them only when the user confirms such a year is required, and state that this path is untested.

## Evidence per year - say which one you have

| Level | Meaning |
|---|---|
| From docs | Follows documentation for that year. Not compiled, not run. |
| Compiles | The pattern compiled against that year's Revit API assemblies. Proves members and signatures exist. Proves nothing about behavior. |
| Ran in Revit | The card's Verify step was run in that year, by the author or a named contributor. |

Do not turn "compiles for 2027" into "works in 2027". When recommending code for a year with no "Ran in Revit" evidence, say so in one line and give the Verify step.
