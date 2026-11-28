# Build, install and debug a C# add-in

**Status:** The starter project is generated, built for Revit 2021 to 2027, packaged and installed by its own installer on GitHub's build machines on every push (see TESTING.md). Pressing F5 in Visual Studio and loading the add-in in Revit have not been run by this project yet. Other facts: From docs (Autodesk add-in registration guide, Microsoft launch profile documentation).

Use this when someone starts a C# add-in, cannot get it to appear in Revit, or wants to stop at a line and look at values.

## Start from the starter

Do not write a C# add-in project from scratch. When you can run code:

`python scripts/db_new_csharp.py --out <folder> --name "<Name>"`

It creates one project that builds for every Revit year from 2021 to 2027, with a new `AddInId`, four commands that already follow the cards (read only, write with one undo step and a skip report, a pick with Esc handled, a window that stays open with an external event), light and dark icons, and the settings below. When you cannot run code, copy the files from `assets/csharp/starter/` and replace `DbStarter` with the add-in's name everywhere, including file names; then put a new GUID in the `.addin` file.

| File | What to change |
|---|---|
| `WriteCommand.cs` | The three settings at the top and the line marked "the write" |
| `ReportCommand.cs` | The category and the test |
| `App.cs` | Button names and tooltips. Nothing slow goes here (references/architecture.md A2) |
| `Compat.cs` | The only file where Revit years differ |
| `<Name>.csproj` | Normally nothing. Years and runtimes are listed once, at the top |

## Three ways to build

| Command | Result |
|---|---|
| `dotnet build -c R24` | Builds for Revit 2024 into `bin\2024\`. Needs Revit 2024 installed, for its API files. |
| `dotnet build -c R24 -p:DeployToRevit=true` | Builds and installs for the current user. Close Revit first. |
| `dotnet build -c R27 -p:RevitApiFromNuGet=true` | Builds for a year that is not installed, with the API taken from a NuGet package. This proves the code compiles for that year, nothing more. |

`R21` to `R27` are the Revit years. The project picks the runtime: .NET Framework 4.8 up to 2024, .NET 8 for 2025 and 2026, .NET 10 for 2027 (references/versions.md). One build never serves two years.

To hand the add-in to someone else: `dotnet build -c R24 "-t:Build;Package"` makes `dist\Revit 2024\` with the add-in folder, the manifest and `Install.cmd`. Zip that folder. The other person unzips it and double-clicks `Install.cmd`, which copies the files to their per-user add-ins folder, clears the "downloaded from the internet" mark Windows puts on them, and writes the manifest with the full path of the DLL (Autodesk's guide asks for the full path).

## Debug with Visual Studio

1. Open the `.csproj` in Visual Studio.
2. In the configuration box on the toolbar choose the Revit year, for example `R24`.
3. In the box beside the green arrow choose the matching profile, "Revit 2024". The profiles are in `Properties\launchSettings.json`; each one starts that year's `Revit.exe`. Edit the path there if Revit is installed somewhere else.
4. Click in the grey margin beside a line in a command to set a breakpoint.
5. Press F5. The project builds, installs itself for the current user, and Revit starts with the debugger attached. The first time, Revit asks whether to load the unsigned add-in: choose Always Load.
6. Open a copy of a model and click the button. Visual Studio stops at the breakpoint; hover over a variable to see its value. F10 runs one line, F5 continues.

The same steps work for the .NET Framework years and the .NET 8 and 10 years. Visual Studio Code with the C# Dev Kit reads the same launch profiles.

After changing code, close Revit before building again. Revit keeps a loaded DLL locked, so the build cannot replace it and stops with a copy error that names the DLL.

## When the button does not appear, or the breakpoint is not hit

Work down this list. Each line is a separate cause.

| Check | How |
|---|---|
| The manifest is in the folder for that Revit year | `%AppData%\Autodesk\Revit\Addins\<year>\<Name>.addin` for one user. All-users folders differ by year: references/versions.md |
| The path in `<Assembly>` is a full path and the DLL is there | Open the `.addin` file in Notepad. A wrong path gives the decoder's `addin-not-found` message |
| `<FullClassName>` is the namespace plus the class | `DoorTools.App`, exactly as in `App.cs`. Otherwise: `wrong-class-name` |
| The build is for this Revit year | An `R24` build does not load in Revit 2025 and the reverse: `could-not-load-assembly` |
| Windows has not blocked the DLL | Files from a downloaded zip can be blocked. Right-click the zip, Properties, Unblock, before unzipping; or use `Install.cmd` |
| Revit was restarted after the build | Revit loads the DLL once, at start |
| Revit is running the DLL you just built | A breakpoint shown hollow with a warning sign means Visual Studio has no matching build loaded. Compare the path in the `.addin` file with the build's output folder |
| The build stopped with CS0104 | A WPF class and a Revit class share a name (`TextBox`, `Line`, `Grid`...). Add `using TextBox = System.Windows.Controls.TextBox;` at the top of that file. Seen in this project's own build |

For any error text, decode it first: `python scripts/db_decode.py -`.

## pyRevit has no build step

A pyRevit script runs as it is; there is nothing to compile or attach to. Print values to the output window, or use `script.get_logger()` and its `debug` messages. Reload pyRevit after changing files in `lib/`. See references/pyrevit.md.

## Verify (10 minutes)

1. Generate a project, run the second build command above with Revit closed, start Revit. The tab and its four buttons appear.
2. Doors Without Mark reports without changing anything. Set Comments on three elements adds one entry to the Undo list, and one Ctrl+Z reverts all three.
3. Pick Wall: press Esc at the prompt. No error dialog.
4. Comment Editor: the window stays open while you select other elements; Apply changes them; closing a project with the window open and clicking Apply does not crash Revit.
5. Switch Revit's theme (Revit 2024 and later): the button icons follow.
6. In Visual Studio, a breakpoint in `WriteCommand.Execute` is hit when the button is clicked.
