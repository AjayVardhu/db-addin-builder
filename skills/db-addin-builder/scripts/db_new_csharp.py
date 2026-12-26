#!/usr/bin/env python3
# db-check: skip-file -- a Python 3 tool of this skill, not Revit code
"""Create a C# Revit add-in project that already follows the db.Addin Builder rule cards.

Copies tested starter files instead of writing them from scratch. Standard library only.

  python db_new_csharp.py --out <folder> --name "Door Tools"
  python db_new_csharp.py --out <folder> --name "Sheet Tools" --kind number --button "Renumber Sheets"
  python db_new_csharp.py --out <folder> --name "Door Tools" --vendor "Your Company" --tab "Door Tools"

Creates <out>/<Name>/ with one project that builds for Revit 2021 to 2027:
  <Name>.csproj          one build per Revit year (R21 ... R27), installs itself for the current user
  <Name>.addin           the manifest, with a new AddInId made for this add-in
  App.cs                 ribbon buttons, light and dark icons
  ReportCommand.cs       reads only            WriteCommand.cs     one undo step, skip report
  PickCommand.cs         Esc handled           ModelessCommand.cs  window that stays open, external event
  Compat.cs, Tools.cs    year differences in one place; scope, worksharing, result report
  Theme.cs, Theme.xaml   light and dark look of the add-in's windows, following Revit
  RenameCommand.cs, NumberCommand.cs   many items, one new value each: complete tools in one call to Job.cs
  Job.cs, JobWindow.cs   that engine: inputs, live preview, borrowing, progress, one undo step, result
  Screens.cs, Screens/   three ready windows: a searchable tick list, progress with Cancel, results
  Properties/launchSettings.json   F5 in Visual Studio starts Revit under the debugger
  Install.cmd            installs a packaged build for the current user (see the Package target)
  Resources/*.png        placeholder icons

--kind keeps one command and prints it: rename (views), number (sheets), report, write, pick, or window (one
that stays open). all, the default, keeps every command.

An existing folder is never overwritten.
"""
import argparse
import re
import sys
import unicodedata
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from db_new_pyrevit import icon_png  # noqa: E402

COMMANDS = {"rename": "RenameCommand", "number": "NumberCommand", "report": "ReportCommand",
            "write": "WriteCommand", "pick": "PickCommand", "window": "ModelessCommand"}
SAFE = ("Shows every new value before anything changes. Left out, with a reason: elements a colleague owns or has changed in "
        "central. Progress with Cancel, one Ctrl+Z undoes the run, the inputs are remembered.")
TELL = {            # what the user should hear, and the check to run in Revit
    "rename": [SAFE, "A name that is taken or has a character Revit forbids is skipped and the others are renamed. Ticked views "
               "can take over each other's names. A prefix is not added twice.",
               "Check: tick two views, add the prefix TEST_, run, then one Ctrl+Z brings both names back."],
    "number": [SAFE, "Sheets keep the order of their present numbers (A-2 before A-10). All or nothing: a number that an unticked "
               "sheet has is named in the window and the button stays off. Ticked sheets can take over each other's numbers.",
               "Check: tick A-101 and A-102 and start at 102: they become A-102 and A-103, and one Ctrl+Z brings them back."]}
STARTER = Path(__file__).resolve().parents[1] / "assets" / "csharp" / "starter"
KEYWORDS = set("""abstract as base bool break byte case catch char checked class const continue decimal default
delegate do double else enum event explicit extern false finally fixed float for foreach goto if implicit in int
interface internal is lock long namespace new null object operator out override params private protected public
readonly ref return sbyte sealed short sizeof stackalloc static string struct switch this throw true try typeof
uint ulong unchecked unsafe ushort using virtual void volatile while""".split())


WINDOWS_RESERVED = set("con prn aux nul".split()) | {"com%d" % n for n in range(1, 10)} | {"lpt%d" % n for n in range(1, 10)}


def starter_words():
    """Every word used in the starter's C# files. A namespace with one of these names would hide
    that class (a namespace called Element hides Revit's Element), and the project would not build."""
    words = set()
    for source in STARTER.glob("*.cs"):
        words.update(re.findall(r"[A-Za-z_]\w*", source.read_text(encoding="utf-8")))
    words.discard("DbStarter")
    return words


def identifier(name):
    """'Door Tools' -> 'DoorTools': a name usable for the namespace, the DLL and the files.
    Accents are removed (Türöffner -> Turoffner). Names that would clash with C#, Windows or a class
    the starter uses get 'Addin' added."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    words = re.findall(r"[A-Za-z0-9]+", plain)
    joined = "".join(word[:1].upper() + word[1:] for word in words)
    if len(re.findall(r"[A-Za-z]", joined)) < 2:
        raise SystemExit("The name needs at least two plain letters (A-Z) to make a project name from: %r" % name)
    if joined[0].isdigit():
        joined = "Addin" + joined
    if joined.lower() in KEYWORDS or joined.lower() in WINDOWS_RESERVED or joined in starter_words():
        joined += "Addin"
    return joined


def xml_text(text):
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def csharp_text(text):
    return text.replace("\\", "\\\\").replace('"', '\\"')


def csharp_layout(xaml):
    """A pyRevit layout for Screens.cs: the clicks are connected in C#, and the bindings use C# names
    ({Binding can_tick} -> {Binding CanTick})."""
    xaml = re.sub(r' Click="\w+"', "", xaml)
    return re.sub(r"\{Binding ([a-z_]+)(?=[,}])",
                  lambda found: "{Binding " + "".join(part.title() for part in found.group(1).split("_")), xaml)


def one_command(text, file_name, command, button):
    """Leaves one button in App.cs, and gives the button and the command's window the user's name."""
    if file_name == "App.cs":
        def keep(found):
            if "typeof(%s)" % command not in found.group(0):
                return ""
            if not button:
                return found.group(0)
            first, _space, rest = button.strip().partition(" ")
            label = csharp_text(first) + (r"\n" + csharp_text(rest) if rest else "")
            return re.sub(r'(AddButton\(panel, dll, "\w+", )"[^"]*"', lambda m: m.group(1) + '"%s"' % label, found.group(0))
        return re.sub(r'            AddButton\(panel, dll,.*?"\);\n', keep, text, flags=re.S)
    if button and file_name == command + ".cs":
        text = re.sub(r'(new Job<\w+>\(|const string Title = )"[^"]*"', lambda m: m.group(1) + '"%s"' % csharp_text(button.strip()), text, count=1)
    return text


def main(argv=None):
    parser = argparse.ArgumentParser(description="Create a C# Revit add-in project from db.Addin Builder starters.")
    parser.add_argument("--out", required=True, help="folder that will hold the project folder")
    parser.add_argument("--name", required=True, help='add-in name, for example "Door Tools"')
    parser.add_argument("--tab", default=None, help="ribbon tab name (default: the add-in name)")
    parser.add_argument("--panel", default="Tools", help="ribbon panel name")
    parser.add_argument("--vendor", default=None, help="your name or company, shown by Revit for the add-in")
    parser.add_argument("--addin-id", default=None, help="keep an existing AddInId (a GUID) instead of making a new one")
    parser.add_argument("--kind", choices=["all"] + sorted(COMMANDS), default="all", help="keep only this command")
    parser.add_argument("--button", default=None, help="with --kind: the button's name, also the title of its window")
    args = parser.parse_args(argv)

    ident = identifier(args.name)
    tab = args.tab or args.name.strip()
    vendor = (args.vendor or args.name).strip()
    addin_id = str(uuid.UUID(args.addin_id)) if args.addin_id else str(uuid.uuid4())
    vendor_id = re.sub(r"[^A-Za-z0-9.]", "", vendor).upper() or ident.upper()

    project = Path(args.out) / ident
    if project.exists():
        raise SystemExit("Already exists, nothing was changed: %s" % project)
    (project / "Properties").mkdir(parents=True)
    (project / "Resources").mkdir()

    for source in sorted(STARTER.rglob("*")):
        if not source.is_file():
            continue
        if args.kind != "all" and source.stem in COMMANDS.values() and source.stem != COMMANDS[args.kind]:
            continue
        text = source.read_text(encoding="utf-8")
        if args.kind != "all":
            text = one_command(text, source.name, COMMANDS[args.kind], args.button)
        if source.suffix == ".cs":
            text = text.replace('TabName = "DbStarter"', 'TabName = "%s"' % csharp_text(tab))
            text = text.replace('PanelName = "Tools"', 'PanelName = "%s"' % csharp_text(args.panel))
        if source.suffix == ".addin":
            text = text.replace("00000000-0000-0000-0000-000000000000", addin_id)
            text = text.replace("<VendorId>DBSTARTER</VendorId>", "<VendorId>%s</VendorId>" % xml_text(vendor_id))
            text = text.replace("<VendorDescription>DbStarter</VendorDescription>",
                                "<VendorDescription>%s</VendorDescription>" % xml_text(vendor))
        text = text.replace("DbStarter", ident)
        relative = source.relative_to(STARTER)
        target = project / relative.parent / relative.name.replace("DbStarter", ident)
        if source.suffix == ".cmd":
            target.write_bytes(text.replace("\r\n", "\n").replace("\n", "\r\n").encode("ascii"))   # Windows line ends
        else:
            target.write_text(text, encoding="utf-8")

    # The look and the three ready windows are one set of files for pyRevit and C#.
    shared = STARTER.parents[1] / "pyrevit"
    (project / "Theme.xaml").write_text((shared / "dbtheme.xaml").read_text(encoding="utf-8"), encoding="utf-8")
    (project / "Screens").mkdir()
    for name, source in (("PickList", "dbpick"), ("Progress", "dbprogress"), ("Results", "dbresult"), ("Job", "dbjob")):
        layout = csharp_layout((shared / (source + ".xaml")).read_text(encoding="utf-8"))
        (project / "Screens" / (name + ".xaml")).write_text(layout, encoding="utf-8")

    for size in (32, 16):
        (project / "Resources" / ("icon%d.png" % size)).write_bytes(icon_png((40, 40, 40), size))
        (project / "Resources" / ("icon%d.dark.png" % size)).write_bytes(icon_png((230, 230, 230), size))

    (project / ".gitignore").write_text("bin/\nobj/\ndist/\n.vs/\n*.user\n", encoding="utf-8")

    print("Created %s" % project)
    print("")
    if args.kind != "all":
        print("The command, %s.cs. Change only what the request needs; the other files need no change and no reading.\n" % COMMANDS[args.kind])
        print((project / (COMMANDS[args.kind] + ".cs")).read_text(encoding="utf-8"))
        for line in TELL.get(args.kind, []):
            print("Tell the user: " + line)
        print("Then: python %s \"%s\"" % (Path(__file__).with_name("db_check.py"), project))
    print("Build and install for Revit 2024 (close Revit first; needs the .NET SDK and Revit 2024):")
    print('  dotnet build "%s" -c R24 -p:DeployToRevit=true' % (project / (ident + ".csproj")))
    print("Then start Revit 2024. Choose 'Always Load' when Revit asks about the unsigned add-in.")
    print("A '%s' tab appears%s. Try it on a copy of a model first." % (tab, "" if args.kind == "all" else " with one button"))
    print("")
    print("Other years: -c R21 ... -c R27. A year that is not installed: add -p:RevitApiFromNuGet=true")
    print("In Visual Studio: open the .csproj, pick the year in the configuration box, press F5.")
    print("AddInId for this add-in (keep it for its whole life): %s" % addin_id)
    return 0


if __name__ == "__main__":
    sys.exit(main())
