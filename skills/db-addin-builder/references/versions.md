# Card 7 - Revit versions, .NET runtimes and ElementId

**Status:** From docs (checked November 2026). Re-check the runtime table at each Revit release.

## Symptom

The add-in loads in one Revit year and fails in another with "Could not load file or assembly", a missing-method error, or nothing on the ribbon. Or it worked until the office installed a Revit update.

For what changed in each Revit year and how to write one codebase for several years, read references/version-matrix.md first. This card covers the build and install side.

## Runtime by Revit version

| Revit | Runtime the add-in must target |
|---|---|
| 2021 - 2024 | .NET Framework 4.8 |
| 2025, 2026 as first released | .NET 8 |
| 2025.5 and 2026.5 updates and later | .NET 10 runtime; the API is unchanged |
| 2027 | .NET 10 |

Microsoft's support for .NET 8 ended on 10 November 2026, so Autodesk moved Revit 2025 and 2026 to the .NET 10 runtime in the 2025.5 and 2026.5 updates ([Autodesk developer blog](https://blog.autodesk.io/autodesk-desktop-products-2025-2026-net-10-updates/)). Autodesk states that add-ins built for .NET 8 should keep working there unless a .NET 10 breaking change or a third-party library affects them. So: keep building the 2025 and 2026 configurations for `net8.0-windows` (that build loads before and after the update), ask which update the user's machines are on, and test the add-in on both when you can. An add-in built for .NET 10 does not load in a 2025 or 2026 that has not had the update.

## Wrong code AI usually writes

- A single old-style .NET Framework project offered for "Revit 2024 to 2026".
- `ElementId.IntegerValue` and `new ElementId(int)`. Both were deprecated in Revit 2024 when ids became 64-bit and removed in Revit 2026. On large ids `IntegerValue` fails.
- Hard-coded reference paths to one Revit install folder.
- A third-party library version that clashes with the one Revit itself loads.

## Right pattern - one project, one build per Revit year

```xml
<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <Configurations>R24;R25;R26;R27</Configurations>
    <UseWPF>true</UseWPF>
    <PlatformTarget>x64</PlatformTarget>
    <LangVersion>latest</LangVersion>
  </PropertyGroup>

  <PropertyGroup Condition="'$(Configuration)'=='R24'">
    <TargetFramework>net48</TargetFramework>
    <RevitVersion>2024</RevitVersion>
  </PropertyGroup>
  <PropertyGroup Condition="'$(Configuration)'=='R25'">
    <TargetFramework>net8.0-windows</TargetFramework>
    <RevitVersion>2025</RevitVersion>
  </PropertyGroup>
  <PropertyGroup Condition="'$(Configuration)'=='R26'">
    <TargetFramework>net8.0-windows</TargetFramework>
    <RevitVersion>2026</RevitVersion>
  </PropertyGroup>
  <PropertyGroup Condition="'$(Configuration)'=='R27'">
    <TargetFramework>net10.0-windows</TargetFramework>
    <RevitVersion>2027</RevitVersion>
  </PropertyGroup>

  <PropertyGroup>
    <DefineConstants>$(DefineConstants);R$(RevitVersion)</DefineConstants>
  </PropertyGroup>

  <ItemGroup>
    <Reference Include="RevitAPI">
      <HintPath>$(ProgramW6432)\Autodesk\Revit $(RevitVersion)\RevitAPI.dll</HintPath>
      <Private>false</Private>
    </Reference>
    <Reference Include="RevitAPIUI">
      <HintPath>$(ProgramW6432)\Autodesk\Revit $(RevitVersion)\RevitAPIUI.dll</HintPath>
      <Private>false</Private>
    </Reference>
  </ItemGroup>
</Project>
```

`Private=false` matters: never copy RevitAPI.dll next to the add-in.

The complete project, with all seven years, the install step and debug settings, comes from `scripts/db_new_csharp.py` (references/debugging.md). Start from that instead of typing this file.

Add R21 to R23 blocks the same way (all `net48`) when those years are supported. Use `#if` blocks only where the API really differs, and keep them in one small compatibility file, not scattered.

No Revit installed for a year? Reference that year's API from a NuGet package of Revit API reference assemblies instead of a HintPath, and build in CI. That gives "Compiles" evidence for years you cannot run.

## ElementId

```csharp
long n = element.Id.Value;              // Revit 2024 and later
var id = new ElementId(n);              // the Int64 constructor
```

If Revit 2023 or older must be supported, wrap this once:

```csharp
public static long IdValue(this ElementId id)
{
#if R2021 || R2022 || R2023
    return id.IntegerValue;
#else
    return id.Value;
#endif
}
```

Store ids as `long` or as text in files and settings, never as `int`.

## The .addin manifest

One manifest per Revit year. The `<Assembly>` path points to that year's build. Each add-in needs its own fixed `<AddInId>` GUID; do not reuse one from a sample.

| Install for | Revit 2021 - 2026 | Revit 2027 |
|---|---|---|
| Current user (no admin rights needed) | `%AppData%\Autodesk\Revit\Addins\<year>\` | the same |
| All users | `%ProgramData%\Autodesk\Revit\Addins\<year>\` | `C:\Program Files\Autodesk\Revit\Addins\<year>\` (needs admin rights) |

Revit 2027 no longer reads the ProgramData folder: a manifest left there is ignored and the add-in is simply missing from the ribbon. The Program Files folder is `Autodesk\Revit\Addins\2027`, not the `Revit 2027` install folder. For a tool one person installs for themselves, use the per-user folder in every year. The bundle folder moves the same way, from `C:\ProgramData\Autodesk\ApplicationPlugins` to `C:\Program Files\Autodesk\ApplicationPlugins`. An installer that asks Revit for the folder gets the new one in 2027: `Application.AllUsersAddinsLocation` returns the Program Files path there, so never hard-code the ProgramData path. Source: [Autodesk developer blog, Revit 2027 SDK](https://blog.autodesk.io/revit-2027-sdk-net-10-api-changes-and-additions/).

Handing the add-in to other people, the question Revit asks about an unsigned add-in, and signing: references/release.md.

## pyRevit

pyRevit scripts are not compiled per Revit year, but the API underneath still changes. The same ElementId and removed-member rules apply. See references/pyrevit.md.

## Verify

1. Build every configuration. Zero warnings about obsolete Revit members in the newest one.
2. Install into each supported Revit year and start Revit. The ribbon button appears and the command runs once on a sample model.
3. Record year, build number and date in TESTING.md. A year that was not opened is "not tested", not "supported".
