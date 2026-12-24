# Share and release a tool

**Status:** From docs and from source, checked 11 December 2026: Autodesk's Revit help ("Security: Unsigned File or Add-In", "Security: Signed File or Add-In"), the Revit API Developers Guide ("Digitally Signing Your Revit Add-in"), the pyRevit documentation and the pyRevit 6.5.5 source. The C# package, its public release build and its installer are built and run on GitHub's build machines on every push (TESTING.md). Loading a released tool in Revit on a second machine has not been run by this project yet.

Use this when a tool works on the author's machine and other people should use it: a colleague, a team, a whole office, or the public. A tool that stays with its author needs none of this.

## Choose the route by who receives it

| Who gets it | pyRevit tool | C# add-in | Dynamo graph |
|---|---|---|---|
| One colleague | Send the `.extension` folder as a zip | Send one year's package (below) | Send the `.dyn` and the list of packages it needs (`python scripts/db_dyn.py graph.dyn`) |
| A team | One shared extension folder that every machine points to | The package on a shared drive, installed per user | A shared folder, run from Dynamo Player |
| A whole office | The same folder, or a repository, set up by IT with the pyRevit command line | IT deploys the files to each machine's add-ins folder | references/no-install.md |
| The public | A public repository with install steps | A signed add-in, one package per Revit year | A package with its dependencies listed |

Before any of these: run the review (references/review.md) and reach "Ready for the tested scope". A tool that only its author has run goes to one colleague first, on a copy of a model.

## Share a pyRevit extension

What travels is the whole `<Name>.extension` folder, with its `lib/` folder. Nothing is compiled.

| Way | Steps | Source and evidence |
|---|---|---|
| A shared folder | Put `<Name>.extension` inside a folder everyone can read, for example `\\server\bim\pyRevit\`. On each machine: pyRevit tab > Settings > Custom Extension Directories > add that parent folder (the folder that holds the `.extension` folder, not the extension itself), then save the settings and reload pyRevit. | pyRevit documentation, "Extensions and Commands": a separate folder for custom extensions, named in Settings. From docs. The parent-folder rule ran in Revit 2024 with pyRevit 6.5.4 |
| The same, done by IT | `pyrevit extensions paths add <folder>` on each machine, in a login or deployment script. | pyRevit command line usage in the 6.5.5 source (`UsagePatterns.txt`). From source |
| A repository | `pyrevit extend ui <Name> <repository url> --dest=<folder>` installs it; `pyrevit extensions update <Name>` or `--all` brings a machine up to date. | Same file. From source |

Rules for an extension other people load:

- Give users read access only to the shared folder. An edit there changes the tool for the whole office on the next reload, so changes are made in a copy, tested, then copied in.
- Every machine needs a pyRevit release that supports its Revit year and the same Python engine the tool was written for (references/tool-versions.md). Write for IronPython 2.7, the default everywhere.
- State the Revit years in each button's `bundle.yaml` (`min_revit_version`, `max_revit_version`). pyRevit compares them with the running Revit year and leaves the button out of a year it was not built for (`is_supported` in the 6.5.5 source).
- No path from the author's machine in any script. Settings and logs are per user (`dbui.Settings`, references/architecture.md A5).
- Put the tool's version and the author's contact in the button tooltip (`bundle.yaml`), so a screenshot of a problem says which version it was.
- An update is a replaced folder and a pyRevit Reload. Tell users when it changes what a button does.

## Release a C# add-in

### Build the package

One package per Revit year, from the starter project (references/debugging.md):

`dotnet build -c R24 -p:PublicRelease=true "-t:Package"`

Repeat with `R21` to `R27` for each year the tool supports. Each run makes `dist\Revit <year>\` with the add-in folder, the manifest and `Install.cmd`. Zip each folder under a name that carries the tool, its version and the Revit year, for example `DoorTools-1.2.0-Revit2024.zip`.

`-p:PublicRelease=true` makes the build for other people: optimised, with no `.pdb` file, so no folder names from the build computer travel with the add-in. The everyday build stays a debug build. For years that are not installed on the build computer add `-p:RevitApiFromNuGet=true`; such a package is compiled for that year and has not been run in it, and the release notes say so.

Set the version once, in `<Version>` in the `.csproj`, and show it in the ribbon tooltip. Keep the `AddInId` in the `.addin` file the same for the life of the tool.

### Install, update, remove

| Step | Per user (no admin rights) | All users |
|---|---|---|
| Install | Unzip, double-click `Install.cmd`. The files go to `%AppData%\Autodesk\Revit\Addins\<year>\` | IT copies the add-in folder and the manifest to the all-users folder for that year. That folder moved in Revit 2027: references/versions.md |
| Update | Close Revit (it locks a loaded DLL), run the new `Install.cmd` | Close Revit, replace the folder |
| Remove | Delete the add-in's folder and its `.addin` file from that year's folder | The same |

Write these three steps into the release notes and try them on a machine that never had the tool, signed in as a standard user (references/architecture.md A9).

### When `Install.cmd` is not enough

The package above suits a team. Some receivers expect an installer that appears in Windows' list of apps:

| Way | Suits | Note |
|---|---|---|
| **MSI**, for example built with WixSharp | An office where IT deploys software centrally, or the public | The Nice3point templates contain a ready installer project (references/debugging.md) |
| **Autodesk bundle** (a `.bundle` folder) | The Autodesk App Store, or one package for several Revit years | The same templates contain a bundle project |

Either one installs the same files as the package, so the checks below stay the same. Decide per user or all users once and keep it: switching can leave two copies of the add-in on a machine. Sources: the templates' wiki (From docs); not built by this project.

### The question Revit asks on first start

Revit checks the signature of every add-in it loads.

| The add-in is | What the user sees | What it means for a release |
|---|---|---|
| Not signed | A security dialog with **Always Load**, **Load Once** and **Do Not Load** | Say so in the install steps, with the add-in's name, so the question is expected. Revit remembers Always Load for the same add-in id loaded from the same location: keep the `AddInId` and the install folder the same in every version, or every update asks again |
| Signed, publisher not yet trusted on that machine | A dialog asking whether to trust the publisher. Always Load covers every file that publisher signs | One question per machine instead of one per add-in |
| Signed, and the certificate is among the machine's Trusted Publishers | No dialog | The route for an office: IT installs the certificate once |

Sources: Autodesk Revit help, "Security: Unsigned File or Add-In" and "Security: Signed File or Add-In" (From docs). The Trusted Publishers row: Autodesk's reply in the Revit API forum thread "Code signing of Revit Addins" (From forum).

Never tell users to lower their office's add-in security settings, and never choose Always Load for them in a script. For a test, Load Once is enough.

### Signing

A signature is worth its cost when the add-in goes to many machines or to the public. A tool for the author's own team can stay unsigned with the question explained.

1. Get a code signing certificate from a certificate authority. A certificate made on the author's own machine is trusted only where IT installs it.
2. Sign the add-in's DLL after the build and before it is zipped, with Microsoft's SignTool: `signtool sign /fd SHA256 /tr <timestamp server url> /td SHA256 /f <certificate.pfx> /p <password> <AddIn>.dll`. The timestamp keeps the signature valid after the certificate expires.
3. Sign every DLL of the add-in, then build the zip. Changing a signed file afterwards breaks its signature, and Revit reports an invalid signature.
4. Keep the certificate file and its password out of the repository and out of chat messages. In a build pipeline they are secrets.

Sources: Revit API Developers Guide, "Digitally Signing Your Revit Add-in" and "Digitally Signing Your App" (the SignTool command with `/fd SHA256`); Microsoft's SignTool documentation for the timestamp options. From docs.

## Before every release

1. `python scripts/db_check.py <folder>`: no ERROR, every WARN fixed or explained.
2. The Revit years on the label match the evidence. "Built for 2021 to 2027, run in 2024" is a correct label; "supports 2021 to 2027" is not, until someone ran each year.
3. A version number, and one line per change that a user would notice.
4. Install, update and remove were each done once on a clean machine.
5. The package holds only the tool: no sample models, no client names, no `.pdb`, no settings file from the author's machine, no `RevitAPI.dll` (the safety check reports `revitapi-copied`).
6. The first-run question is described in the install steps.
7. Users know where the log is and how to report a problem: Revit year and build, tool version, what was selected, the message (references/architecture.md A5).

## Verify (15 minutes, on a second machine, standard user)

1. Follow only the written install steps. Revit starts, the expected question appears once, and the button is on the ribbon.
2. Run the read-only command on a copy of a model: the same counts as on the author's machine.
3. Install the next version over it without removing the first: the tooltip shows the new version and Revit asks nothing new.
4. Remove it by the written steps: Revit starts with no add-in error and the button is gone.
