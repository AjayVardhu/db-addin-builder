"""The interface kit: dbui helpers, the --kind window starter run with Revit/WPF stand-ins,
and the XAML file. None of this is a test inside Revit."""
import json
import runpy
import sys
import tempfile
import unittest
import xml.dom.minidom
from pathlib import Path
from types import SimpleNamespace as N
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "skills" / "db-addin-builder" / "assets" / "pyrevit"
sys.path.insert(0, str(ASSETS))
sys.path.insert(0, str(ROOT / "skills" / "db-addin-builder" / "scripts"))
import dbui  # noqa: E402
import db_check  # noqa: E402
import db_new_pyrevit  # noqa: E402


class Helpers(unittest.TestCase):
    def test_counts_and_scope_choices(self):
        self.assertEqual(dbui.count_text(1, "door"), "1 door")
        self.assertEqual(dbui.count_text(42, "door"), "42 doors")
        self.assertEqual(dbui.count_text(0, "category", "categories"), "0 categories")
        self.assertEqual([key for _label, key in dbui.scope_options(3, 90, "door")],
                         [dbui.PICK, dbui.VIEW, dbui.MODEL])
        self.assertEqual(dbui.scope_options(3, 90, "door")[2][0], "Whole model (90 doors)")
        # no category given: the whole model is never offered
        self.assertEqual([key for _label, key in dbui.scope_options(3, None)], [dbui.PICK, dbui.VIEW])

    def test_reasons_are_grouped_most_common_first(self):
        skipped = [(1, "Owned by Ana"), (2, "Already 'X'"), (3, "Already 'X'"), (4, "No 'Mark' parameter")]
        self.assertEqual(dbui.group_reasons(skipped),
                         [("Already 'X'", 2), ("Owned by Ana", 1), ("No 'Mark' parameter", 1)])
        self.assertEqual(dbui.group_reasons([]), [])

    def test_settings_round_trip_and_damage(self):
        with tempfile.TemporaryDirectory() as tmp:
            first = dbui.Settings("Set Comments / v2", folder=tmp)
            self.assertEqual(first.get("value", "CHECKED"), "CHECKED")
            self.assertTrue(first.set("value", u"Geprüft"))
            self.assertEqual(Path(first.path).parent, Path(tmp))
            self.assertNotIn("/", Path(first.path).name)
            self.assertEqual(dbui.Settings("Set Comments / v2", folder=tmp).get("value"), u"Geprüft")
            Path(first.path).write_text("{ not json", encoding="utf-8")
            self.assertEqual(dbui.Settings("Set Comments / v2", folder=tmp).get("value", "d"), "d")
            Path(first.path).write_text("[1, 2]", encoding="utf-8")
            self.assertEqual(dbui.Settings("Set Comments / v2", folder=tmp).get("value", "d"), "d")
            # a folder that cannot be created: the save fails quietly, the tool goes on
            blocked = dbui.Settings("x", folder=str(Path(first.path) / "sub"))
            self.assertFalse(blocked.set("value", 1))
            self.assertEqual(blocked.get("value"), 1)


    def test_to_json_is_ascii_and_reads_back(self):
        value = {"value": u"Gepr\u00fcft \"q\" \\ \n\t \U0001F600 \u4e2d", "n": 3, "f": 1.5, "b": True,
                 "none": None, "list": [1, "a", False], "neg": -2, "nested": {"k": u"\u00e9"}}
        text = dbui.to_json(value)
        self.assertTrue(all(ord(ch) < 127 for ch in text))
        self.assertEqual(json.loads(text), value)


class Xaml(unittest.TestCase):
    def test_window_xaml(self):
        text = (ASSETS / "window.xaml").read_text(encoding="utf-8")
        root = xml.dom.minidom.parseString(text).documentElement
        names = {el.getAttribute("x:Name") for el in root.getElementsByTagName("*") if el.hasAttribute("x:Name")}
        script = (ASSETS / "window_script.py").read_text(encoding="utf-8")
        for name in names:                       # every named control is used by the script
            self.assertIn("self." + name, script + "self.value_label self.cancel_btn", name)
        buttons = {b.getAttribute("x:Name"): b for b in root.getElementsByTagName("Button")}
        self.assertEqual(buttons["ok_btn"].getAttribute("IsDefault"), "True")       # Enter
        self.assertEqual(buttons["cancel_btn"].getAttribute("IsCancel"), "True")    # Esc
        self.assertEqual(buttons["ok_btn"].getAttribute("Click"), "ok_click")
        self.assertIn("def ok_click", script)
        for colour in ("Background=", "Foreground=", "#"):    # colours are left to Windows and the theme
            self.assertNotIn(colour, text.split("-->", 1)[1])
        self.assertNotIn('Topmost="True"', text)


class WindowStarter(unittest.TestCase):
    """Runs window_script.py itself, with pyRevit, Revit and WPF replaced by stand-ins."""

    def run_script(self, values, act, selected=3, remembered=None):
        case = self
        self.transactions, self.output, self.alerts = [], [], []
        self.params = [N(IsReadOnly=False, StorageType="String", value=v) for v in values]
        for p in self.params:
            p.AsString = lambda p=p: p.value
            p.Set = lambda new, p=p: setattr(p, "value", new) or True
        self.params[0:0] = []
        elements = [N(Id=i + 100, Name="Door", param=p) for i, p in enumerate(self.params)][:selected]
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        if remembered is not None:
            dbui.Settings("__TITLE__", folder=tmp.name).set("value", remembered)

        class Event(object):
            def __init__(self):
                self.handlers = []

            def __iadd__(self, handler):
                self.handlers.append(handler)
                return self

        class TextBox(object):
            def __init__(self):
                self.TextChanged, self._text, self.focused = Event(), "", False

            Text = property(lambda self: self._text,
                            lambda self, value: (setattr(self, "_text", value),
                                                 [h(self, None) for h in self.TextChanged.handlers]) and None)

            def Focus(self):
                self.focused = True

            def SelectAll(self):
                pass

        class Window(object):
            def __init__(self, xaml):
                case.assertEqual(xaml, "ui.xaml")
                self.scope_tb, self.summary_tb = N(Text=""), N(Text="")
                self.value_tb, self.preview_lb = TextBox(), N(ItemsSource=None)
                self.ok_btn, self.closed = N(IsEnabled=True), False

            def show_dialog(self):
                case.window = self
                act(self)

            def Close(self):
                self.closed = True

        class Transaction(object):
            def __init__(self, doc, name):
                self.name, self.state = name, "new"
                case.transactions.append(self)

            def Start(self):
                self.state = "started"

            def Commit(self):
                self.state = "committed"
                return "Committed"

            def HasStarted(self):
                return self.state != "new"

            def HasEnded(self):
                return self.state == "committed"

            def RollBack(self):
                self.state = "rolled back"

        def leave():
            raise SystemExit

        db = N(BuiltInParameter=N(ALL_MODEL_INSTANCE_COMMENTS="COMMENTS"), StorageType=N(String="String"),
               Transaction=Transaction, TransactionStatus=N(Committed="Committed"))
        out = N(print_md=self.output.append, linkify=lambda i: i,
                print_table=lambda **kw: self.output.append(kw["table_data"]))
        pyrevit = N(revit=N(doc=N(IsWorkshared=False)), DB=db,
                    forms=N(WPFWindow=Window, alert=lambda *a, **k: self.alerts.append(a)),
                    script=N(get_output=lambda: out, exit=leave))
        compat = N(find_param=lambda el, key: el.param, id_value=lambda i: i,
                   environment_note=lambda: getattr(self, "note", ""))
        real_settings = dbui.Settings
        with patch.dict(sys.modules, {"pyrevit": pyrevit, "dbcompat": compat}), \
                patch.object(dbui, "choose_scope", lambda title: (elements, "selection") if elements else (None, None)), \
                patch.object(dbui, "Settings", lambda name: real_settings(name, folder=tmp.name)):
            try:
                runpy.run_path(str(ASSETS / "window_script.py"), run_name="__main__")
            except SystemExit:
                pass
        return real_settings("__TITLE__", folder=tmp.name)

    def test_ok_writes_once_and_remembers(self):
        def act(window):
            self.assertEqual(window.value_tb.Text, "CHECKED")            # first run: the default
            self.assertTrue(window.value_tb.focused)
            self.assertIn("3 elements from the selection", window.scope_tb.Text)
            self.assertIn("Will change: 2.  Will skip: 1.", window.summary_tb.Text)
            self.assertIn("1 - Already 'CHECKED'", window.summary_tb.Text)
            window.value_tb.Text = "NEW"                                 # typing refreshes the preview
            self.assertIn("Will change: 3.  Will skip: 0.", window.summary_tb.Text)
            self.assertEqual(window.preview_lb.ItemsSource[0], "Door [100]:  ''  ->  'NEW'")
            self.assertEqual([p.value for p in self.params], ["", "CHECKED", "old"])   # nothing written yet
            window.ok_click(None, None)

        settings = self.run_script(["", "CHECKED", "old"], act)
        self.assertTrue(self.window.closed)
        self.assertEqual([p.value for p in self.params], ["NEW", "NEW", "NEW"])
        self.assertEqual([(t.name, t.state) for t in self.transactions], [("Set Comments on elements", "committed")])
        self.assertIn("**Changed:** 3  |  **Skipped:** 0  |  Scope: selection", self.output)
        self.assertEqual(settings.get("value"), "NEW")

    def test_result_names_the_setup_when_it_is_not_the_reference_one(self):
        self.note = "Running in Revit 2026 | pyRevit 7.1.0 | IronPython 2.7.12."
        self.run_script(["", "", ""], lambda window: window.ok_click(None, None))
        self.assertEqual(self.output[-1], "*Running in Revit 2026 | pyRevit 7.1.0 | IronPython 2.7.12.*")
        self.note = ""                                                     # the reference setup: no extra line
        self.run_script(["", "", ""], lambda window: window.ok_click(None, None))
        self.assertEqual(self.output[-1], "One Ctrl+Z undoes this whole change.")

    def test_cancel_changes_nothing(self):
        settings = self.run_script(["a", "b", "c"], lambda window: None, remembered="LAST")
        self.assertEqual(self.window.value_tb.Text, "LAST")                # the remembered value is offered
        self.assertEqual([p.value for p in self.params], ["a", "b", "c"])
        self.assertEqual(self.transactions, [])
        self.assertEqual(self.output, [])
        self.assertEqual(settings.get("value"), "LAST")

    def test_ok_is_off_when_nothing_would_change(self):
        def act(window):
            self.assertFalse(window.ok_btn.IsEnabled)
            self.assertEqual(window.preview_lb.ItemsSource, [])
            window.value_tb.Text = "other"
            self.assertTrue(window.ok_btn.IsEnabled)

        self.run_script(["CHECKED", "CHECKED"], act, selected=2)
        self.assertEqual(self.transactions, [])

    def test_long_preview_is_cut(self):
        def act(window):
            self.assertEqual(len(window.preview_lb.ItemsSource), 201)
            self.assertEqual(window.preview_lb.ItemsSource[-1], "... and 50 more")

        self.run_script([""] * 250, act, selected=250)

    def test_no_scope_no_window(self):
        self.window = None
        self.run_script([], lambda window: self.fail("no window expected"), selected=0)
        self.assertIsNone(self.window)


class Generator(unittest.TestCase):
    def test_window_kind(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_new_pyrevit.main(["--out", tmp, "--button", "Set Fire Rating", "--kind", "window"])
            base = Path(tmp) / "MyTools.extension"
            button = base / "MyTools.tab" / "Tools.panel" / "Set Fire Rating.pushbutton"
            for name in ("script.py", "ui.xaml", "bundle.yaml", "icon.png", "icon.dark.png"):
                self.assertTrue((button / name).is_file(), name)
            self.assertIn('TOOL_TITLE = "Set Fire Rating"', (button / "script.py").read_text(encoding="utf-8"))
            for helper in ("dbcompat.py", "dbui.py", "dbcsv.py"):
                self.assertTrue((base / "lib" / helper).is_file(), helper)
            self.assertEqual(db_check.main([tmp]), 0)
            # read and write buttons get no ui.xaml
            db_new_pyrevit.main(["--out", tmp, "--button", "Audit", "--kind", "read"])
            self.assertFalse((base / "MyTools.tab" / "Tools.panel" / "Audit.pushbutton" / "ui.xaml").exists())

    def test_starters_use_the_shared_scope_chooser(self):
        for name in ("read_script.py", "write_script.py", "window_script.py"):
            text = (ASSETS / name).read_text(encoding="utf-8")
            self.assertIn("dbui.choose_scope(", text, name)
        csharp = (ASSETS.parent / "csharp" / "starter")
        self.assertIn("Tools.Targets(uidoc, Title, out scope, BuiltInCategory.OST_Doors",
                      (csharp / "ReportCommand.cs").read_text(encoding="utf-8"))
        tools = (csharp / "Tools.cs").read_text(encoding="utf-8")
        for needed in ("Pick elements now", "Active view (", "Whole model (",
                       "Autodesk.Revit.Exceptions.OperationCanceledException"):
            self.assertIn(needed, tools)


if __name__ == "__main__":
    unittest.main()
