# Build, install and debug a C# add-in

**Status:** The starter project is generated, built for Revit 2021 to 2027, packaged and installed by its own installer on GitHub's build machines on every push. The default build (API files from an installed Revit) is built there for 2024 and 2025 against a stand-in folder with the same layout (see TESTING.md). Pressing F5 in Visual Studio and loading the add-in in Revit have not been run by this project yet. Other facts: From docs (Autodesk add-in registration guide, Microsoft launch profile documentation).

Use this when someone starts a C# add-in, cannot get it to appear in Revit, or wants to stop at a line and look at values.

## Start from the starter

Do not write a C# add-in project from scratch. When you can run code:

`python scripts/db_new_csharp.py --out <folder> --name "<Name>"`

It creates one project that builds for every Revit year from 2021 to 2027, with a new `AddInId`, four commands that already follow the cards (read only, write with one undo step and a skip report, a pick with Esc handled, a window that stays open with an external event), light and dark icons, and the settings below. When you cannot run code, copy the files from `assets/csharp/starter/` (and `assets/pyrevit/dbtheme.xaml` as `Theme.xaml`) and replace `DbStarter` with the add-in's name everywhere, including file names; then put a new GUID in the `.addin` file.

| File | What to change |
|---|---|
| `WriteCommand.cs` | The three settings at the top and the line marked "the write" |
| `ReportCommand.cs` | The category and the test |
| `App.cs` | Button names and tooltips. Nothing slow goes here (references/architecture.md A2) |
| `Compat.cs` | The only file where Revit years differ |
| `Theme.xaml` | The colours of the add-in's windows, light and dark (references/ux-look.md) |
| `<Name>.csproj` | Normally nothing. Years and runtimes are listed once, at the top |

A project that already uses the **Nice3point templates** (`dotnet new install Nice3point.Revit.Templates`) keeps them: they bring their own build for many Revit years, dependency injection, logging and an installer project. Keep that structure and apply the cards to the code in it. For a new product with several developers and an installer they are a good choice; for a first add-in or an office tool the starter here is smaller. Source: the project's README (From docs).

## Three ways to build

| Command | Result |
|---|---|
| `dotnet build -c R24` | Builds for Revit 2024 into `bin\2024\`. Needs Revit 2024 installed, for its API files. |
| `dotnet build -c R24 -p:DeployToRevit=true` | Builds and installs for the current user. Close Revit first. |
| `dotnet build -c R27 -p:RevitApiFromNuGet=true` | Builds for a year that is not installed, with the API taken from a NuGet package. This proves the code compiles for that year, nothing more. |
| `dotnet build -c R24 -p:PublicRelease=true "-t:Package"` | The package for other people: optimised, no `.pdb` file (references/release.md). |

`R21` to `R27` are the Revit years. The project picks the runtime: .NET Framework 4.8 up to 2024, .NET 8 for 2025 and 2026, .NET 10 for 2027 (references/versions.md). One build never serves two years.

To hand the add-in to someone else: `dotnet build -c R24 "-t:Package"` makes `dist\Revit 2024\` with the add-in folder, the manifest and `Install.cmd`. Zip that folder. The other person unzips it and double-clicks `Install.cmd`, which copies the files to their per-user add-ins folder, clears the "downloaded from the internet" mark Windows puts on them, and writes the manifest with the full path of the DLL (Autodesk's guide asks for the full path). Windows may ask whether to run a downloaded `.cmd` file. On an office computer where IT restricts PowerShell the manifest step can fail; the script says so, and the manifest can then be written by hand from the table further down. That package holds a debug build and its `.pdb` file, which contains folder names from the computer that built it: right for a colleague who may need to debug. For anyone else add `-p:PublicRelease=true`: the build is optimised and the package has no `.pdb`. Sharing, the first-start question and signing: references/release.md.

## Debug with Visual Studio

1. Open the `.csproj` in Visual Studio.
2. In the configuration box on the toolbar choose the Revit year, for example `R24`.
3. In the box beside the green arrow choose the matching profile, "Revit 2024". The profiles are in `Properties\launchSettings.json`; each one starts that year's `Revit.exe`. Edit the path there if Revit is installed somewhere else. The year in step 2 and the profile must match: otherwise one year's Revit starts and the add-in was built and installed for another.
4. Click in the grey margin beside a line in a command to set a breakpoint.
5. Press F5. The project builds, installs itself for the current user, and Revit starts with the debugger attached. The first time, Revit asks whether to load the unsigned add-in: choose Always Load.
6. Open a copy of a model and click the button. Visual Studio stops at the breakpoint; hover over a variable to see its value. F10 runs one line, F5 continues.

The steps are the same for the .NET Framework years and the .NET 8 and 10 years; switching between the two groups changes the runtime the project targets, and Visual Studio may need the project reloaded or rebuilt once. Microsoft documents that Visual Studio Code with the C# Dev Kit can use `launchSettings.json` too. None of this section has been run by this project yet.

After changing code, close Revit before building again. Revit keeps a loaded DLL locked, so the build cannot replace it and stops with a copy error that names the DLL.

## When the button does not appear, or the breakpoint is not hit

Work down this list. Each line is a separate cause.

| Check | How |
|---|---|
| The manifest is in the folder for that Revit year | `%AppData%\Autodesk\Revit\Addins\<year>\<Name>.addin` for one user. All-users folders differ by year: references/versions.md |
| The path in `<Assembly>` is a full path and the DLL is there | Open the `.addin` file in Notepad. A wrong path gives the decoder's `addin-not-found` message |
| `<FullClassName>` is the namespace plus the class | `DoorTools.App`, exactly as in `App.cs`. Otherwise: `wrong-class-name` |
| The build is for this Revit year | An `R24` build is not for Revit 2025 and the reverse. It may fail at load or later, when a command runs: `could-not-load-assembly` |
| Windows has not blocked the DLL | Files from a downloaded zip can be blocked. Right-click the zip, Properties, Unblock, before unzipping; or use `Install.cmd` |
| Revit was restarted after the build | Revit loads the DLL once, at start |
| Revit is running the DLL you just built | A breakpoint shown hollow with a warning sign means Visual Studio has no matching build loaded. Compare the path in the `.addin` file with the build's output folder |
| The build stopped with "Revit <year> is not installed on this computer" | The project looks for that year's API files in `C:\Program Files\Autodesk\Revit <year>`. Choose an installed year or add `-p:RevitApiFromNuGet=true` |
| The build warns MSB3277 about `System.Drawing` or `Microsoft.VisualBasic` (Revit 2025 and later) | The project lacks `<UseWindowsForms>true</UseWindowsForms>`. The starter has it. Seen in this project's own build |
| The build stopped with CS0104 | A WPF class and a Revit class share a name (`TextBox` here; other shared names behave the same). Add `using TextBox = System.Windows.Controls.TextBox;` at the top of that file. Seen in this project's own build |

For any error text, decode it first: `python scripts/db_decode.py -`.

## Three tools that save hours

None of them is part of this skill; all three are free and widely used by Revit developers. Check the company's rules before installing an add-in.

| Tool | What it is for | When to reach for it |
|---|---|---|
| **RevitLookup** (open source) | Shows every property and parameter of the selected element as Revit stores it | Before writing code that reads or writes a parameter: find its real name, whether it is on the instance or the type, its storage type and whether it is read-only. This replaces guessing (rule 10, rule 11). |
| **Revit Add-In Manager** (open source, by Chuong Ho) | Loads and runs a built DLL in a running Revit, and again after a rebuild | While developing a C# command: no restart of Revit for every change. A final test still installs the add-in the normal way, because that is how users get it. |
| **Revit's journal file** | A text file Revit writes for every session, with errors and add-in loading | When Revit crashes, or an add-in does not load and shows no message. Folder: `%LOCALAPPDATA%\Autodesk\Revit\Autodesk Revit <year>\Journals`; the highest number is the latest session. Search it for the add-in's name. Remove project and user names before pasting any of it into an AI assistant. |

For someone who is not a programmer, RevitLookup is the one to suggest: "select the door, open RevitLookup, and tell me what it shows for the parameter".

## Automatic tests inside Revit

Keep the logic apart from the Revit calls and test it without Revit first (references/architecture.md): that is fast and needs nothing installed. For what only Revit can answer (does the write arrive, does the family load), a C# project can add tests that run in a real Revit:

- **RevitUnit** (open source, NuGet package `Nice3point.TUnit.Revit`) runs tests with the TUnit framework on Revit's own thread. A test class inherits `RevitApiTest`, or `RevitApiUiTest` when it needs the user interface. Reference it as `Version="$(RevitVersion).*"` and run `dotnet test` with that year's configuration.
- It needs a licensed Revit of that year on the computer, so it does not run on an ordinary build server.
- Give each test its own document, made before it and closed without saving after it. Tests that share one document pass alone and fail together.
- Good first tests: the write reaches the parameter, a second run changes nothing, a skipped element is reported, a refused commit counts as zero.

Source: the project's README (github.com/Nice3point/RevitUnit), read 24 December 2026. From docs; not run by this project.

## pyRevit has no build step

A pyRevit script runs as it is; there is nothing to compile or attach to. Print values to the output window, or use `script.get_logger()` and its `debug` messages. Reload pyRevit after changing files in `lib/`. See references/pyrevit.md.

## Verify (10 minutes)

1. Generate a project, run the second build command above with Revit closed, start Revit. The tab and its four buttons appear.
2. Doors Without Mark reports without changing anything. Set Comments on three elements adds one entry to the Undo list, and one Ctrl+Z reverts all three.
3. Pick Wall: press Esc at the prompt. No error dialog.
4. Comment Editor: the window stays open while you select other elements; Apply changes them; closing a project with the window open and clicking Apply does not crash Revit.
5. Switch Revit's theme (Revit 2024 and later): the button icons follow.
6. In Visual Studio, a breakpoint in `WriteCommand.Execute` is hit when the button is clicked.
