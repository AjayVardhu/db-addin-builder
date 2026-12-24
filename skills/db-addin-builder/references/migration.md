# Moving a tool to Revit 2025, 2026 or 2027

**Status:** From docs, checked 11 December 2026: the Revit 2025, 2026 and 2027 API "What's New" pages, Autodesk's guide "Migrating From .NET 4.8 to .NET 8", the Autodesk developer blog and the pyRevit source. Every row names its source and its evidence. C# of the starter and the cards: Compiles 2021-2027. Ran in Revit: 2024 only; no row on this page has been run in Revit 2025, 2026 or 2027 by this project.

Use this when a tool that works in one Revit year must work in a newer one, when an office installs a new Revit year or a Revit update, or when a user reports "it worked last year". references/version-matrix.md is the short table of what differs by year; this page is the work list for crossing each year.

## How to use this page

1. Name the jump: the newest year the tool works in, and the year it must reach. Ask for the update too (Help > About Autodesk Revit shows it): Revit 2025.5 and 2026.5 changed the runtime.
2. Read every section between the two years. A tool going from 2023 to 2026 crosses "Into Revit 2025" and "Into Revit 2026".
3. Do the work list at the end in order. It starts with a record of what the tool does today and ends with the same run in the new year (references/upgrade.md, rule zero).
4. Keep one codebase. A change for the new year goes into the compatibility helper (`Compat.cs`, `lib/dbcompat.py`) so the older years keep working.

Evidence words on this page: **From docs** means the fact is in the named source. **From source** means it was read in that release's source code. **Compiles** means this project's checks build that C# against the year's API on every push. **From forum** means a report by a named developer, not confirmed by Autodesk's documentation.

## Into Revit 2025 (from 2024 or older)

The largest jump. Revit left .NET Framework.

| What changes | Affects | What to do | Source and evidence |
|---|---|---|---|
| Revit runs on .NET 8. An add-in built for .NET Framework 4.8 does not load. | Every C# add-in | Rebuild for `net8.0-windows` in an SDK-style project. `scripts/db_new_csharp.py` makes that project with one build per year; move the code into it instead of converting an old project file by hand. | Revit 2025 API What's New, "Revit now on .NET 8": add-ins "will need to be rebuilt". From docs. Starter: Compiles R25 |
| The project file format | C# projects in the old style | SDK-style project; `<TargetFramework>net8.0-windows</TargetFramework>`; `<UseWPF>true</UseWPF>` and `<UseWindowsForms>true</UseWindowsForms>` where used; delete the `System.*` references; `packages.config` becomes `PackageReference`. | Autodesk, "Migrating From .NET 4.8 to .NET 8". From docs |
| Build warning MSB3277 about conflicting versions of `System.Drawing` | C# builds for 2025 and later | `<UseWindowsForms>true</UseWindowsForms>` (the starter has it) or `<FrameworkReference Include="Microsoft.WindowsDesktop.App" />`. | Same guide. Reproduced in this project's build (decoder entry `msb3277-revit-desktop`) |
| Build warning CA1416 "only supported on Windows" | C# builds for 2025 and later | `[assembly: System.Runtime.Versioning.SupportedOSPlatform("windows")]` once in the project. | Same guide. From docs |
| Libraries | Any add-in with third-party DLLs | Each library needs a build for .NET 8. Match the versions Revit 2025 itself loads: CefSharp 119.4.30, Newtonsoft.Json 13.0.1. Fewer libraries is the durable fix (references/architecture.md A7). | Same guide, component versions; What's New, "CefSharp upgrade". From docs |
| `Process.Start(path)` no longer opens a file, folder or web page | C# and pyRevit code that opens the result file or a help page | `new ProcessStartInfo(path) { UseShellExecute = true }`. The default was true on .NET Framework and is false on .NET 8. | Same guide, "Behavior changes". From docs |
| `Encoding.Default` is UTF-8, not the Windows code page | Reading or writing CSV and text files with no encoding named | Name the encoding. Write UTF-8 with a byte order mark for Excel (references/data-exchange.md). | Same guide. From docs |
| Number and text behaviour: `double.ToString()` prints different digits, `string.Compare` follows ICU rules, `List<T>.Sort()` orders equal items differently | Tools that compare numbers as text, sort names, or build keys from formatted values | Format with an explicit format (`"G15"` reproduces the old text), compare names with `StringComparison.Ordinal` when the order must not depend on culture, and never rely on the order of equal items. Compare the "before" and "after" results value by value. | Same guide. From docs |
| `BinaryFormatter`, `Thread.Abort`, `Assembly.CodeBase`, `Delegate.BeginInvoke` | Old add-ins that saved settings in binary form, or located their folder through `CodeBase` | Save settings as JSON or XML; find the add-in folder with `Assembly.Location`. | Same guide. From docs |
| `BuiltInParameterGroup` overloads are removed: `FamilyManager.AddParameter`, `FamilyManager.ReplaceParameter`, `BindingMap.Insert`, `BindingMap.ReInsert` | Tools that add shared, project or family parameters | `GroupTypeId` (references/shared-parameters.md has the pattern for 2021 and for 2022 on). | Revit 2025 API What's New, "Obsolete API removal". From docs. Card 13: Compiles 2021-2027 |
| `ParameterFilterRuleFactory` string rules with a case-sensitive argument are removed | Tools that build view filters or parameter filters | Call the overload without the `bool`. When 2022 or older is also supported, put the call in the compatibility helper and build every year. | Revit 2025 API What's New, "Obsolete API removal". From docs |
| `UIThemeManager.DefaultTheme` is removed | Theme-aware ribbon code written for 2024 | `UIThemeManager.CurrentTheme` (the starter's `Compat.cs` reads it). | Revit 2025 API What's New. From docs. Starter: Compiles R25 |
| Macros: the Macro Manager is rebuilt, C# is the only macro language, and the document-level macro members are deprecated | Revit macros, VB.NET and Python macros | Move the macro to pyRevit, Dynamo or an add-in (references/no-install.md). | Revit 2025 API What's New, "Add-ins and macro changes". From docs |
| pyRevit must be a release built for Revit 2025 | Every pyRevit tool | Update pyRevit before anything else: 4.8.16 has no Revit 2025 runtime; 5.3.1, 6.5.5, 7.1.0 and 7.2.0 have one (references/tool-versions.md). The script stays one file for all years. | pyRevit source, `dev/pyRevitLabs.PyRevit.Runtime/<year>`. From source |
| Dynamo 3.0 | Graphs with Python nodes | CPython3 engine; IronPython2 nodes need the DynamoIronPython2.7 package on every machine. Open a copy of the graph, never the original. | Dynamo Primer host map; references/tool-versions.md. From docs |
| `ElementId.IntegerValue` and `new ElementId(int)` still work and warn | All code | Change them now: they are removed in 2026. | Revit 2026 API What's New. From docs |

## Into Revit 2026

| What changes | Affects | What to do | Source and evidence |
|---|---|---|---|
| `ElementId.IntegerValue` and the `ElementId(int)` constructor are removed | C#: does not compile. pyRevit: the script fails on the line that uses them | `id.Value` and `new ElementId(long)`; for 2023 and older keep one helper (`Compat.cs`, `dbcompat.id_value`). The safety check reports `element-id-int` and `removed-api`. | Revit 2026 API What's New, "Obsolete API removal". From docs. Starter and cards: Compiles R26 |
| Revit no longer installs CefSharp | Add-ins with a web view that relied on Revit's copy | Ship the browser library with the add-in, and expect a clash when another add-in loads a different CefSharp. | Revit 2026 API What's New, "CefSharp removal". From docs |
| `Floor.SlabShapeEditor` and `RoofBase.SlabShapeEditor` properties, `SlabShapeEditor.DrawPoint` and `DrawSplitLine` are removed | Tools that shape floors and roofs | `GetSlabShapeEditor()`, `AddPoint(XYZ)`, `AddSplitLine(...)`. | Revit 2025 and 2026 API What's New. From docs |
| An add-in can ask for its own loading context | Add-ins whose libraries clash with another add-in | In the `.addin` file: `<ManifestSettings><UseRevitContext>False</UseRevitContext></ManifestSettings>`, with an optional `<ContextName>`. It applies to every add-in in that manifest, and the add-in must then ship every library it uses. It is optional in 2026. A developer's test project showed two add-ins still sharing a library in Revit 2026.1, so prove the isolation with the two add-ins that clash before relying on it. | Revit 2026 API What's New, "Option for Add-in Dependency Isolation". From docs. The 2026.1 report: Autodesk Revit API forum, "Context Isolation in Revit 2026". From forum |
| `Curve.Intersect(Curve)` and `Curve.Intersect(Curve, out IntersectionResultArray)` are deprecated | Geometry code. It still runs in 2026 and 2027 and warns at build | `Intersect(Curve, CurveIntersectionResultOption.Simple)` or `.Detailed`. Older years have only the deprecated overloads, so the call goes into the compatibility helper with a branch per year, and every year is built. | Revit 2026 API What's New. From docs |
| Rebar "hook" members are deprecated in favour of "termination" members; `Document.NewZone()` and `Mechanical.Zone` members in favour of `GenericZone`; `Viewport.ViewportPositioning` in favour of `ViewAnchor` | Structural rebar tools, MEP zone tools, sheet layout tools | Move to the replacements in 2026. All of these are removed in 2027. | Revit 2026 and 2027 API What's New. From docs |
| The 2026.5 update moves Revit 2026 to the .NET 10 runtime (2025.5 does the same for 2025). The API is unchanged | Every C# add-in on an updated machine | Keep the `net8.0-windows` build: it loads before and after the update. A `net10.0` build does not load in a 2025 or 2026 without the update. Ask which update each machine has and run the tool on both (references/versions.md). | Autodesk developer blog, "Autodesk desktop products 2025, 2026: .NET 10 updates". From docs |
| pyRevit must be a release built for Revit 2026 | Every pyRevit tool | 5.3.1, 6.5.5, 7.1.0 and 7.2.0 have a Revit 2026 runtime. | pyRevit source. From source |
| Dynamo 3.4 to 3.7 | Graphs | Same engine rules as 2025. | Dynamo Primer host map. From docs |

## Into Revit 2027

| What changes | Affects | What to do | Source and evidence |
|---|---|---|---|
| Revit runs on .NET 10 | Every C# add-in | Build `net10.0-windows` with the .NET 10 SDK. Visual Studio 2022 cannot target it: use Visual Studio 2026 or `dotnet build -c R27` (references/tool-versions.md). A `global.json` that pins an older SDK must be raised. Read Microsoft's breaking-change lists for .NET 9 and .NET 10 for the libraries the add-in uses. | Revit 2027 API What's New; Autodesk developer blog, "Revit 2027 SDK: .NET 10, API Changes and Additions". From docs. Starter: Compiles R27 |
| The all-users add-in folder moves from `C:\ProgramData\Autodesk\Revit\Addins\2027` to `C:\Program Files\Autodesk\Revit\Addins\2027`; `ApplicationPlugins` moves the same way | Installers and deployment scripts. A manifest in the old folder is not read: the add-in is missing from the ribbon with no message | Install per user (`%AppData%\Autodesk\Revit\Addins\2027`, unchanged), or ask Revit for the folder with `Application.AllUsersAddinsLocation`. Never hard-code the ProgramData path (references/versions.md). | Same two sources. From docs |
| More manifest settings for loading contexts: `<UseAllContextsForDependencyResolution>`, `<PublicAssemblies>`, `<Dependencies>` with `<DependsOnClientId>` and `<DependsOnContext>` | Add-ins that share a library with another add-in on purpose | Use them only when two add-ins must share an assembly; otherwise leave them out. `<UseRevitContext>` still defaults to True: an add-in is isolated only when its manifest says False. | Revit 2027 API What's New, "Isolation Settings". From docs |
| Removed: the rebar hook members (`Rebar.GetHookOrientation`, `SetHookOrientation`, `RebarHookOrientation`, the older `Rebar.CreateFromCurves` overloads), `Document.NewZone()` and the `Mechanical.Zone` members, `Viewport.ViewportPositioning`, `MassSurfaceData` | Structural, MEP and sheet tools | The termination members (`GetTerminationOrientation`, `BarTerminationsData`), `GenericZone`, `Viewport.ViewAnchor`, and for `MassSurfaceData` the energy analysis classes that page names. | Revit 2027 API What's New, "Obsolete API removal". From docs |
| Deprecated, still present: `ModelPathUtils.CloudRegionUS` and `CloudRegionEMEA`; `Creation.Document.NewPointBoundaryConditions`, `NewLineBoundaryConditions`, `NewAreaBoundaryConditions`; `EnergyDataSettings.GetFromDocument`; `FabricationPart.GetDimensions`; the parameters `INSTANCE_FREE_HOST_PARAM` and `TAG_LEADER_TYPE`; `ViewType.PresureLossReport` | Cloud model tools, structural analysis, energy, fabrication, tags | `ModelPathUtils.GetAllCloudRegions()`; `BoundaryConditions.CreatePointBoundaryConditions` and its line and area forms; `EnergyDataSettings.GetEnergyDataSettings`; `GetDimensionDefinitions()`; `INSTANCE_FREE_HOST_ID`, `TAG_LEADER_START_TYPE` and `TAG_LEADER_END_TYPE`; `ViewType.PressureLossReport`. | Revit 2027 API What's New. From docs |
| pyRevit must be a release built for Revit 2027 | Every pyRevit tool | 6.5.5, 7.1.0 and 7.2.0 have a Revit 2027 runtime; 5.3.1 does not. pyRevit 7 has no runtime for Revit 2020 and older, so an office that also runs such a year stays on pyRevit 6. | pyRevit source. From source |
| Dynamo 4 | Graphs with Python nodes | PythonNet3 is the default engine, and CPython3 nodes are converted when the graph is opened, with a backup kept (references/upgrade.md). | Revit 2027 What's New; Dynamo blog. From docs |

## The work list

1. **Record what the tool does now**, in the year it works in: selection, counts, three or four values before and after, the report (references/upgrade.md).
2. **Run the safety check** on the code: `python scripts/db_check.py <folder>`. For a year jump read `element-id-int`, `removed-api` and `removed-units-api` first.
3. **C#: build for the target year with warnings shown.** With the starter project, `dotnet build -c R26 -p:RevitApiFromNuGet=true` needs no Revit installed. An error names a removed member: find it in the tables above. A warning CS0618 names a deprecated member: it works this year and is a break in a later one, so list each for the user with its replacement.
4. **Libraries.** For each third-party DLL: is there a build for the target runtime, and does Revit load its own copy of it? (references/architecture.md A7)
5. **pyRevit: update pyRevit first**, then reload. A script error on the first click is decoded before the code is changed (`scripts/db_decode.py`).
6. **Install.** One manifest per year in that year's folder, pointing at that year's build. For 2027 check the all-users folder.
7. **Run the tool in the new year** on the same copy of the model with the same input, and compare with the record from step 1. Then one Ctrl+Z.
8. **Say what was proven.** "Builds for 2026" and "ran in 2026 on <model>" are different statements; give the one that is true, and give the user the steps for the other.

## What to say about evidence

This skill's C# compiles against the Revit 2021 to 2027 API on every push, and its patterns were run in Revit 2024. When the target is 2025, 2026 or 2027, say in one line that the code is built for that year and give the Verify step below, so the first run in that year is a planned check on a copy of the model.

## Sources

- Revit 2025 API What's New (the text of the SDK's `RevitAPI.chm`), as published by Autodesk's Jeremy Tammik: https://jeremytammik.github.io/tbc/a/2036_whats_new_2025.html
- Autodesk, "Migrating From .NET 4.8 to .NET 8" (a section of the Revit 2025 `RevitAPI.chm`): https://jeremytammik.github.io/tbc/a/doc/migrating_to_net_core_8.html
- Revit 2026 API What's New, read at https://rvtdocs.com/2026/whats-new/ (a copy of the SDK text).
- Revit 2027 API What's New, read at https://rvtdocs.com/2027/whats-new/ (a copy of the SDK text).
- Autodesk developer blog, "Revit 2027 SDK: .NET 10, API Changes and Additions": https://blog.autodesk.io/revit-2027-sdk-net-10-api-changes-and-additions/
- Autodesk developer blog, .NET 10 updates for the 2025 and 2026 products: https://blog.autodesk.io/autodesk-desktop-products-2025-2026-net-10-updates/
- Autodesk Revit API forum, "Context Isolation in Revit 2026": https://forums.autodesk.com/t5/revit-api-forum/context-isolation-in-revit-2026/td-p/13661248
- pyRevit source at tags 4.8.16, 5.3.1, 6.5.5, 7.1.0 and 7.2.0; the Dynamo Primer host map (both detailed in references/tool-versions.md).

The complete list of members removed or deprecated in a year is in that year's What's New page. The tables above hold the ones that reach everyday tools; for a member not named here, search that page for it before changing code.

## Verify (15 minutes, in the new Revit year, on a copy of the model)

1. Revit starts with no add-in error, and the ribbon button or pyRevit tab is there.
2. The read-only command gives the same counts as the record made in the old year.
3. The write command changes the same elements to the same values, reports the same skips, and one Ctrl+Z undoes it.
4. A dialog that shows lengths shows them in the project's units, and a file the tool writes opens in Excel with accented names intact.
5. On a machine with the 2025.5 or 2026.5 update and on one without: steps 1 to 3 pass on both.
