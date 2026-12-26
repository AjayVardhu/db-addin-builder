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
        for bound in ("name", "before", "after"):       # the preview binds to dbui.PreviewRow
            self.assertIn("{Binding %s}" % bound, text)
            self.assertTrue(hasattr(dbui.PreviewRow("Door [1]", "", "A"), bound))
        buttons = {b.getAttribute("x:Name"): b for b in root.getElementsByTagName("Button")}
        self.assertEqual(buttons["ok_btn"].getAttribute("IsDefault"), "True")       # Enter
        self.assertEqual(buttons["cancel_btn"].getAttribute("IsCancel"), "True")    # Esc
        self.assertEqual(buttons["ok_btn"].getAttribute("Click"), "ok_click")
        self.assertIn("def ok_click", script)
        for colour in ("Background=", "Foreground=", "#"):    # colours are left to Windows and the theme
            self.assertNotIn(colour, text.split("-->", 1)[1])
        self.assertNotIn('Topmost="True"', text)


def contrast(first, second):
    """WCAG contrast ratio of two #RRGGBB colours."""
    def light(colour):
        parts = [int(colour[i:i + 2], 16) / 255.0 for i in (1, 3, 5)]
        parts = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in parts]
        return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]
    one, two = light(first), light(second)
    return (max(one, two) + 0.05) / (min(one, two) + 0.05)


class PickList(unittest.TestCase):
    def test_search_ticks_and_words(self):
        import dbpick
        rows = [dbpick.Row("Level 1", 1, "1:100"), dbpick.Row("Level 2", 2, note="Already on A-102", ticked=True),
                dbpick.Row(u"Schnitt Geb\u00e4ude", 3, "1:50", ticked=True)]
        self.assertEqual([r.ticked for r in rows], [False, False, True])     # a row with a note is never ticked
        self.assertEqual([r.value for r in rows if dbpick.matches(r, "100 LEVEL")], [1])
        self.assertEqual(len([r for r in rows if dbpick.matches(r, "  ")]), 3)
        self.assertEqual(dbpick.status_text(rows, rows[:2]), "1 of 3 ticked (1 not shown by this search)")
        dbpick.tick(rows, True)
        self.assertEqual([r.value for r in rows if r.ticked], [1, 3])
        self.assertEqual(dbpick.button_text("Place", 1, "view"), "Place 1 view")
        self.assertEqual(dbpick.button_text("Place", 0, "view"), "Place")
        self.assertEqual(dbpick.button_text("Delete", 2, "family", "families"), "Delete 2 families")


class ProgressAndResult(unittest.TestCase):
    def test_a_short_job_needs_no_window_and_errors_come_out(self):
        import dbprogress
        done = []
        self.assertTrue(dbprogress.run("Updating doors", iter([1, 2, 3]), done.append))
        self.assertTrue(dbprogress.run("Updating doors", [], done.append))
        self.assertEqual(done, [1, 2, 3])
        with self.assertRaises(ZeroDivisionError):
            dbprogress.run("Updating doors", [0], lambda n: 1 // n)
        self.assertEqual(dbprogress.progress_text(1, 1, "door"), "1 of 1 door")
        self.assertEqual(dbprogress.progress_text(12, 5000, "family", "families"), "12 of 5,000 families")

    def test_result_words_and_order(self):
        import dbresult
        self.assertEqual(dbresult.headline(39, 3, "door"), "Changed 39 doors. Skipped 3.")
        self.assertEqual(dbresult.headline(0, 1, "door"), "Nothing was changed. Skipped 1 door.")
        self.assertEqual(dbresult.headline(0, 0), "Nothing was changed.")
        self.assertEqual(dbresult.headline(2, 0, "family", "families", verb="Renamed"), "Renamed 2 families. Skipped 0.")
        rows = [dbresult.Row("a", "x"), dbresult.Row("b", "y"), dbresult.Row("c\tc", "y\nz"), dbresult.Row("d", "y")]
        self.assertEqual([r.name for r in dbresult.by_reason(rows)], ["b", "d", "a", "c\tc"])
        self.assertEqual(dbresult.table_text(rows[1:3]), "b\ty\r\nc c\ty z")
        many = [dbresult.Row("a", str(i)) for i in range(6)]
        self.assertEqual(dbresult.reasons_text(many).splitlines()[-1], "and 2 more reasons")


class CSharpScreens(unittest.TestCase):
    """Screens.cs reads the same layouts: every name and binding it relies on must exist in them."""

    def test_names_and_bindings(self):
        import re
        import db_new_csharp
        code = (ASSETS.parent / "csharp" / "starter" / "Screens.cs").read_text(encoding="utf-8")
        starter = ASSETS.parent / "csharp" / "starter"
        job = (starter / "JobWindow.cs").read_text(encoding="utf-8")
        parts = dict(zip(("PickList", "Progress", "Results"), re.split(r"public static class (?:Progress|Results)\b", code)))
        parts["Job"], code = job, code + job
        for name, source in (("PickList", "dbpick"), ("Progress", "dbprogress"), ("Results", "dbresult"), ("Job", "dbjob")):
            layout = db_new_csharp.csharp_layout((ASSETS / (source + ".xaml")).read_text(encoding="utf-8"))
            self.assertNotIn("Click=", layout)
            self.assertIn('"%s.xaml"' % name, parts[name])
            for wanted in re.findall(r'Part<\w+>\(window, "(\w+)"\)', parts[name]):
                self.assertIn('x:Name="%s"' % wanted, layout, name)
            for bound in re.findall(r"\{Binding (\w+)[,}]", layout):
                self.assertRegex(code, r"public \w+ %s \{ get;" % bound)


class Look(unittest.TestCase):
    """dbtheme.xaml: the light and dark palettes, and the windows that use them."""

    def setUp(self):
        root = xml.dom.minidom.parseString((ASSETS / "dbtheme.xaml").read_text(encoding="utf-8")).documentElement
        self.palettes = {
            d.getAttribute("x:Key"): {b.getAttribute("x:Key"): b.getAttribute("Color")
                                      for b in d.getElementsByTagName("SolidColorBrush")}
            for d in root.getElementsByTagName("ResourceDictionary")}

    def test_both_palettes_have_the_same_names_and_enough_contrast(self):
        light, dark = self.palettes["Db.Light"], self.palettes["Db.Dark"]
        self.assertEqual(set(light), set(dark))
        for name, palette in self.palettes.items():
            pairs = [(text, back, 4.5) for back in ("Db.Window", "Db.Surface")
                     for text in ("Db.Text", "Db.Muted", "Db.Error", "Db.Warning", "Db.Success")]
            pairs += [("Db.Text", back, 4.5) for back in ("Db.Hover", "Db.Pressed")]
            pairs += [("Db.AccentText", back, 4.5) for back in ("Db.Accent", "Db.AccentHover", "Db.AccentPressed")]
            pairs += [("Db.SelectionText", "Db.Selection", 4.5)]
            pairs += [(line, back, 3.0) for back in ("Db.Window", "Db.Surface") for line in ("Db.InputBorder", "Db.Accent")]
            for front, back, least in pairs:
                with self.subTest(palette=name, front=front, back=back):
                    self.assertGreaterEqual(contrast(palette[front], palette[back]), least)

    def test_every_name_used_exists_and_no_window_sets_a_colour(self):
        import re
        theme = (ASSETS / "dbtheme.xaml").read_text(encoding="utf-8")
        known = set(re.findall(r'x:Key="(Db\.\w+)"', theme))
        files = [ASSETS / name for name in ("dbtheme.xaml", "dbpick.xaml", "dbprogress.xaml", "dbresult.xaml", "dbjob.xaml", "window.xaml", "modeless_ui.xaml", "panel_ui.xaml")]
        for path in files:
            text = path.read_text(encoding="utf-8")
            used = set(re.findall(r"\{(?:Dynamic|Static)Resource (Db\.\w+)\}", text))
            self.assertTrue(used and used <= known, (path.name, used - known))
            if path.name != "dbtheme.xaml":
                self.assertNotRegex(re.sub(r"<!--.*?-->", "", text, flags=re.S), r"#[0-9A-Fa-f]{6}|Foreground=|Background=")

    def test_without_wpf_the_theme_steps_aside(self):
        import dbtheme
        self.assertFalse(dbtheme.is_dark())
        self.assertFalse(dbtheme.apply(N()))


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
                self.scope_tb, self.summary_tb, self.reasons_tb = N(Text=""), N(Text=""), N(Text="")
                self.value_tb, self.preview_lb = TextBox(), N(ItemsSource=None)
                self.ok_btn, self.closed = N(IsEnabled=True, Content="OK"), False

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
        compat = N(find_param=lambda el, key: el.param, id_value=lambda i: i, name_of=lambda e: e.Name,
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
            self.assertIn("1 - Already 'CHECKED'", window.reasons_tb.Text)
            self.assertEqual(window.ok_btn.Content, "Set on 2 elements")
            window.value_tb.Text = "NEW"                                 # typing refreshes the preview
            self.assertIn("Will change: 3.  Will skip: 0.", window.summary_tb.Text)
            row = window.preview_lb.ItemsSource[0]
            self.assertEqual((row.name, row.before, row.after), ("Door [100]", "(empty)", "NEW"))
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
            self.assertEqual(window.ok_btn.Content, "Set")
            self.assertEqual(window.preview_lb.ItemsSource, [])
            window.value_tb.Text = "other"
            self.assertTrue(window.ok_btn.IsEnabled)

        self.run_script(["CHECKED", "CHECKED"], act, selected=2)
        self.assertEqual(self.transactions, [])

    def test_long_preview_is_cut(self):
        def act(window):
            self.assertEqual(len(window.preview_lb.ItemsSource), 200)
            self.assertIn("The list shows the first 200.", window.reasons_tb.Text)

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
            for helper in ("dbcompat.py", "dbui.py", "dbcsv.py", "dbtheme.py", "dbtheme.xaml", "dbpick.py", "dbpick.xaml",
                           "dbprogress.py", "dbprogress.xaml", "dbresult.py", "dbresult.xaml",
                           "dbjob.py", "dbjob.xaml", "dbxl.py", "dbreport.py"):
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
