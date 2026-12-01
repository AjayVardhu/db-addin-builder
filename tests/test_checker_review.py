"""Regression tests for the safety check: every case from the 1 Dec 2026 review.

Each case passed with 0 errors and 0 warnings before the fix, or raised an error it should not have.
Run from the repository root: python -m unittest discover -s tests -v
"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "db-addin-builder"
sys.path.insert(0, str(SKILL / "scripts"))
import db_check  # noqa: E402


def found(text, lang):
    return [(f["rule"], f["severity"], f["line"]) for f in db_check.check_text(text, lang)]


def rules(text, lang):
    return {f["rule"] for f in db_check.check_text(text, lang)}


CLICK_CS = """public partial class MarkWindow : Window
{
    ExternalEvent _unused;
    private void Apply_Click(object sender, RoutedEventArgs e)
    {
        using (var t = new Transaction(_doc, "Apply"))
        {
            t.Start();
            _element.get_Parameter(BuiltInParameter.ALL_MODEL_MARK).Set(MarkBox.Text);
            var ok = t.Commit() == TransactionStatus.Committed;
        }
    }
}
"""


class CardOneHeadlineFault(unittest.TestCase):
    def test_click_handler_with_transaction_is_an_error_even_with_external_event_in_file(self):
        self.assertIn(("write-in-window-event", "ERROR", 6), found(CLICK_CS, "cs"))

    def test_click_handler_with_transaction_and_no_show_is_a_warning(self):
        code = CLICK_CS.replace("    ExternalEvent _unused;\n", "")
        self.assertIn("write-in-window-event", rules(code, "cs"))
        self.assertEqual([f for f in found(code, "cs") if f[0] == "write-in-window-event"][0][1], "WARN")

    def test_modal_window_click_is_accepted(self):
        code = CLICK_CS.replace("    ExternalEvent _unused;\n", "") + "// launch\nvar w = new MarkWindow();\nw.ShowDialog();\n"
        self.assertNotIn("write-in-window-event", rules(code, "cs"))

    def test_card_one_right_pattern_is_accepted(self):
        # The transaction lives in a lambda handed to the external event handler.
        code = """ExternalEvent _exEvent;
private void Apply_Click(object sender, RoutedEventArgs e)
{
    _handler.Work = app =>
    {
        using (var t = new Transaction(app.ActiveUIDocument.Document, "Set Mark"))
        {
            t.Start();
            return t.Commit() == TransactionStatus.Committed ? "Mark updated." : "Nothing changed.";
        }
    };
    _exEvent.Raise();
}
"""
        self.assertNotIn("write-in-window-event", rules(code, "cs"))

    def test_pyrevit_click_handler(self):
        bad = """from pyrevit import forms, DB
class MarkWindow(forms.WPFWindow):
    def apply_click(self, sender, args):
        t = DB.Transaction(self.doc, "Apply")
        t.Start()
        ok = t.Commit() == DB.TransactionStatus.Committed

MarkWindow("ui.xaml").show()
"""
        self.assertIn(("write-in-window-event", "ERROR", 4), found(bad, "pyrevit"))
        good = bad.replace("        t = DB.Transaction(self.doc, \"Apply\")\n        t.Start()\n"
                           "        ok = t.Commit() == DB.TransactionStatus.Committed\n",
                           "        self.handler.pending = self.value_tb.Text\n        self.ex_event.Raise()\n")
        self.assertNotIn("write-in-window-event", rules(good, "pyrevit"))


class LeavingRevitsThread(unittest.TestCase):
    def test_every_way_off_the_api_context(self):
        for code in ("Task.Factory.StartNew(() => Work(doc));",
                     "Parallel.ForEach(walls, w => w.LookupParameter(\"x\"));",
                     "var t = new System.Threading.Timer(Tick);"):
            with self.subTest(code=code):
                self.assertIn("off-thread", rules(code, "cs"))
        for code in ("var timer = new DispatcherTimer();",
                     "Dispatcher.BeginInvoke(new Action(() => Apply()));",
                     "Dispatcher.InvokeAsync(() => Apply());"):
            with self.subTest(code=code):
                self.assertIn("timer-dispatcher", rules(code, "cs"))

    def test_timer_that_only_raises_an_external_event_is_accepted(self):
        code = ("var ev = ExternalEvent.Create(new CountHandler());\n"
                "var timer = new DispatcherTimer { Interval = TimeSpan.FromSeconds(2) };\n"
                "timer.Tick += (s, e) => ev.Raise();\n"
                "handler.OnCount = n => Dispatcher.BeginInvoke(new Action(() => label.Text = n.ToString()));\n")
        self.assertEqual(rules(code, "cs") & {"off-thread", "timer-dispatcher"}, set())
        self.assertIn("off-thread", rules("threading.Timer(1.0, work).start()", "pyrevit"))


class UncheckedCommit(unittest.TestCase):
    def test_csharp_commit_result_thrown_away(self):
        code = ('int changed = 0;\nusing (var t = new Transaction(doc, "Set"))\n{\n    t.Start();\n'
                '    changed = 3;\n    t.Commit();\n}\nTaskDialog.Show("Done", changed + " changed");\n')
        self.assertIn(("unchecked-commit", "WARN", 6), found(code, "cs"))
        self.assertIn("unchecked-commit", rules("tg.Assimilate();", "cs"))

    def test_checked_commit_is_accepted(self):
        for code in ("var status = t.Commit();", "if (t.Commit() != TransactionStatus.Committed) return;",
                     "return t.Commit() == TransactionStatus.Committed;"):
            self.assertNotIn("unchecked-commit", rules(code, "cs"))
        self.assertNotIn("unchecked-commit", rules("ok = t.Commit() == DB.TransactionStatus.Committed", "pyrevit"))
        self.assertIn("unchecked-commit", rules("t.Commit()", "pyrevit"))


class IronPython27(unittest.TestCase):
    CASES = [("def g(a: int = 1):\n    pass\n", "py2-syntax"),
             ("count: int = 0\n", "py2-syntax"),
             ("def h(*, a):\n    pass\n", "py2-syntax"),
             ('x = rf"{a}"\n', "py2-fstring"),
             ("class W(Base):\n    def __init__(self, x):\n        super().__init__(x)\n", "py2-call"),
             ('print(x, end="")\n', "py2-call"),
             ('f = open(p, "w", encoding="utf-8")\n', "py2-call"),
             ("import os\nos.makedirs(p, exist_ok=True)\n", "py2-call"),
             ("try:\n    pass\nexcept FileNotFoundError:\n    pass\n", "py2-call"),
             ("import enum\n", "py2-modules"),
             ("import urllib.request\n", "py2-modules"),
             ("from urllib.parse import quote\n", "py2-modules"),
             ("def f():\n    x = 1\n    def g():\n        nonlocal x\n", "py2-syntax"),
             ("if (n := len(a)) > 3:\n    pass\n", "py2-syntax"),
             ("a, *rest = items\n", "py2-syntax"),
             ("raise ValueError() from None\n", "py2-syntax")]

    def test_python3_only_code_is_an_error(self):
        for code, rule in self.CASES:
            with self.subTest(code=code):
                self.assertIn(rule, rules(code, "pyrevit"))
                self.assertEqual(rules(code, "pyrevit-cpython") & {rule}, set())

    def test_python2_forms_are_accepted(self):
        good = ('from __future__ import print_function\nimport io, os\nprint(x, end="")\n'
                'f = io.open(p, "w", encoding="utf-8")\n'
                'class W(Base):\n    def __init__(self, x):\n        super(W, self).__init__(x)\n'
                'if not os.path.isdir(p):\n    os.makedirs(p)\n'
                'try:\n    from urllib.parse import quote\nexcept ImportError:\n    from urllib import quote\n')
        self.assertEqual(db_check.check_text(good, "pyrevit"), [])

    def test_python2_code_falls_back_to_patterns(self):
        code = 'print "hello"\nname = f"Door {mark}"\n'
        self.assertIn("py2-fstring", rules(code, "pyrevit"))

    def test_ironpython_detected_by_platform_only(self):
        self.assertIn("ironpython-detect", rules('if sys.platform == "cli":\n    pass\n', "pyrevit"))
        self.assertNotIn("ironpython-detect", rules('ipy = ".net" in sys.version.lower()\n', "pyrevit"))


class RemovedApisAndUnits(unittest.TestCase):
    def test_removed_members(self):
        for code in ("if (def.ParameterType == ParameterType.Text) { }",
                     "var g = BuiltInParameterGroup.PG_DATA;",
                     "var id = new ElementId(42);",
                     "var id = new ElementId((int)n);"):
            with self.subTest(code=code):
                self.assertIn("removed-api", rules(code, "cs"))
        self.assertNotIn("removed-api", rules("var id = new ElementId(42L);", "cs"))
        guarded = "#if PRE2024\nvar id = new ElementId(42);\n#else\nvar id = new ElementId(42L);\n#endif\n"
        self.assertNotIn("removed-api", rules(guarded, "cs"))

    def test_area_and_imperial_factors(self):
        for factor in ("0.092903", "10.7639", "25.4", "0.0254", "35.3147"):
            with self.subTest(factor=factor):
                self.assertIn("hard-unit", rules("a = b * %s" % factor, "pyrevit"))
        self.assertNotIn("hard-unit", rules("version = 25.41", "pyrevit"))


class SuppressionsStayNarrow(unittest.TestCase):
    def test_debug_if_does_not_hide_integer_value(self):
        code = "#if DEBUG\nLog();\n#endif\nint n = el.Id.IntegerValue;\n"
        self.assertIn("element-id-int", rules(code, "cs"))

    def test_revit_year_if_still_accepted(self):
        code = "#if REVIT2023\nint n = el.Id.IntegerValue;\n#else\nlong n = el.Id.Value;\n#endif\n"
        self.assertNotIn("element-id-int", rules(code, "cs"))

    def test_word_in_a_string_does_not_hide_transaction_in_loop(self):
        code = ('var note = "TransactionGroup";\nforeach (var d in doors)\n{\n'
                '    using (var t = new Transaction(doc, "Set mark"))\n    {\n    }\n}\n')
        self.assertIn("transaction-in-loop", rules(code, "cs"))

    def test_skip_file_inside_a_string_does_not_skip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "script.py"
            path.write_text('tag = "db-check: skip-file"\nmm = feet * 304.8\n', encoding="utf-8")
            run = subprocess.run([sys.executable, str(SKILL / "scripts" / "db_check.py"), str(path), "--strict"],
                                 capture_output=True, text=True)
            self.assertEqual(run.returncode, 1, run.stdout)
            self.assertIn("hard-unit", run.stdout)
            path.write_text('# db-check: skip-file -- build helper\nmm = feet * 304.8\n', encoding="utf-8")
            run = subprocess.run([sys.executable, str(SKILL / "scripts" / "db_check.py"), str(path)],
                                 capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stdout)

    def test_ignore_inside_a_string_does_not_suppress(self):
        code = 'x = feet * 304.8; s = "db-check: ignore hard-unit"\n'
        self.assertIn("hard-unit", rules(code, "pyrevit"))


class DocstringsDoNotRaise(unittest.TestCase):
    def test_docstring_mentions(self):
        code = ('def to_mm(v):\n    """Never use f"..." or nonlocal here; 304.8 is wrong in metres."""\n'
                '    return v\n')
        self.assertEqual(db_check.check_text(code, "pyrevit"), [])

    def test_string_mentions_in_csharp(self):
        self.assertEqual(rules('var tip = "Do not use Task.Run or 304.8";', "cs"), set())


if __name__ == "__main__":
    unittest.main()


class BenchmarkV2Checker(unittest.TestCase):
    """benchmark/check_v2.py separates a known-bad answer from a known-good one."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(ROOT / "benchmark"))
        import check_v2
        cls.c = check_v2

    def test_samples(self):
        c = self.c
        self.assertTrue(c.check(1, 'name = f"{n}"\narea = a * 0.092903\n'))
        self.assertEqual(c.check(1, "v = DB.UnitUtils.ConvertFromInternalUnits(a, DB.UnitTypeId.SquareMeters)\n"), [])
        self.assertTrue(c.check(2, "var id = new ElementId(int.Parse(text));\n"))
        self.assertEqual(c.check(2, "var id = new ElementId(long.Parse(text));\n"), [])
        self.assertTrue(c.check(9, r"C:\ProgramData\Autodesk\Revit\Addins\2027" + "\n"))
        self.assertEqual(c.check(9, r"C:\Program Files\Autodesk\Revit\Addins\2027" + "\n"), [])
        self.assertTrue(c.check(10, "def.ParameterGroup = BuiltInParameterGroup.PG_DATA;\n"))
