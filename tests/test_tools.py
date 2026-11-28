"""Tests for the skill's scripts. Standard library only.

Run from the repository root: python -m unittest discover -s tests -v
"""
import io
import json
import py_compile
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "db-addin-builder"
sys.path.insert(0, str(SKILL / "scripts"))
import db_check  # noqa: E402
import db_new_pyrevit  # noqa: E402
sys.path.insert(0, str(ROOT / "benchmark"))
import check_static  # noqa: E402


def rules(text, lang):
    return {f["rule"] for f in db_check.check_text(text, lang)}


def errors(text, lang):
    return [f for f in db_check.check_text(text, lang) if f["severity"] == "ERROR"]


def code_blocks(reference, language):
    text = (SKILL / "references" / reference).read_text(encoding="utf-8")
    return re.findall(r"```" + language + r"\n(.*?)```", text, re.S)


class FaultsAreCaught(unittest.TestCase):
    def test_transaction_in_loop_csharp(self):
        bad = 'foreach (var d in doors)\n{\n    using (var t = new Transaction(doc, "Set mark"))\n    {\n    }\n}\n'
        self.assertIn("transaction-in-loop", rules(bad, "cs"))

    def test_transaction_in_loop_python(self):
        bad = 'for d in doors:\n    with revit.Transaction("Set mark"):\n        pass\n'
        self.assertIn("transaction-in-loop", rules(bad, "pyrevit"))

    def test_transaction_group_is_accepted(self):
        ok = ('with revit.TransactionGroup("Renumber"):\n    for d in doors:\n'
              '        with revit.Transaction("step"):\n            pass\n')
        self.assertNotIn("transaction-in-loop", rules(ok, "pyrevit"))

    def test_hard_coded_units(self):
        self.assertIn("hard-unit", rules("double mm = feet * 304.8;", "cs"))
        self.assertIn("hard-unit", rules("feet = mm / 304.8", "pyrevit"))
        self.assertNotIn("hard-unit", rules("version = 1304.85", "pyrevit"))

    def test_removed_units_api(self):
        self.assertIn("removed-units-api", rules("UnitUtils.Convert(x, DisplayUnitType.DUT_MILLIMETERS)", "cs"))

    def test_off_thread(self):
        self.assertIn("off-thread", rules("Task.Run(() => DoRevitWork(doc));", "cs"))
        self.assertIn("off-thread", rules("t = threading.Thread(target=work)", "pyrevit"))

    def test_host_version_compared_with_number(self):
        self.assertIn("host-version-compare", rules("if HOST_APP.version >= 2024:\n    pass", "pyrevit"))
        self.assertNotIn("host-version-compare", rules("if int(HOST_APP.version) >= 2024:\n    pass", "pyrevit"))
        self.assertNotIn("host-version-compare", rules("if HOST_APP.is_newer_than(2023):\n    pass", "pyrevit"))

    def test_pyrevit_transaction_wrapper_hides_refused_commit(self):
        self.assertIn("pyrevit-unchecked-commit", rules('with revit.Transaction("Set"):\n    pass\n', "pyrevit"))
        self.assertNotIn("pyrevit-unchecked-commit", rules('with revit.TransactionGroup("All"):\n    pass\n', "pyrevit"))
        self.assertNotIn("pyrevit-unchecked-commit",
                         rules('t = DB.Transaction(doc, "Set")\nok = t.Commit()\n', "pyrevit"))

    def test_modeless_without_external_event(self):
        self.assertIn("modeless-no-event", rules("var w = new MyWindow();\nw.Show();", "cs"))
        self.assertNotIn("modeless-no-event", rules("w.ShowDialog();", "cs"))
        self.assertNotIn("modeless-no-event", rules('TaskDialog.Show("a", "b");', "cs"))
        self.assertNotIn("modeless-no-event", rules('var td = new TaskDialog("a");\ntd.Show();', "cs"))
        self.assertNotIn("modeless-no-event", rules('td = TaskDialog("a")\ntd.Show()', "pyrevit"))
        self.assertNotIn("modeless-no-event", rules("if (confirm.Show() != TaskDialogResult.Yes) return;", "cs"))
        self.assertIn("modeless-no-event", rules('MyWin("ui.xaml").show()', "pyrevit"))
        self.assertNotIn("modeless-no-event", rules("forms.SelectFromList.show(items)", "pyrevit"))

    def test_element_id_integer_value(self):
        self.assertIn("element-id-int", rules("int n = el.Id.IntegerValue;", "cs"))
        guarded = "#if PRE2024\nreturn id.IntegerValue;\n#else\nreturn id.Value;\n#endif"
        self.assertNotIn("element-id-int", rules(guarded, "cs"))

    def test_static_document(self):
        self.assertIn("static-document", rules("public static Document Doc;", "cs"))
        self.assertNotIn("static-document", rules("public static Document GetDoc(UIApplication a) { return null; }", "cs"))

    def test_ironpython_breakers(self):
        self.assertIn("py2-fstring", rules('name = f"Door {mark}"', "pyrevit"))
        self.assertNotIn("py2-fstring", rules('name = f"Door {mark}"', "pyrevit-cpython"))
        self.assertNotIn("py2-fstring", rules('path = pick_file("pdf")', "pyrevit"))
        self.assertIn("py2-syntax", rules("def run(doc) -> None:\n    pass", "pyrevit"))
        self.assertIn("py2-modules", rules("from pathlib import Path", "pyrevit"))

    def test_invented_forms_member(self):
        self.assertIn("unknown-forms-member", rules('forms.show_message("Done")', "pyrevit"))
        self.assertNotIn("unknown-forms-member", rules('forms.alert("Done")', "pyrevit"))

    def test_dynamo(self):
        bad = "from RevitServices.Persistence import DocumentManager\nfrom pyrevit import forms\nel.LookupParameter('Mark').Set('1')\n"
        found = rules(bad, "dynamo")
        self.assertIn("dynamo-pyrevit", found)
        self.assertIn("dynamo-no-transaction", found)

    def test_heavy_startup(self):
        bad = ('class App : IExternalApplication {\n public Result OnStartup(UIControlledApplication a) {\n'
               '  var s = File.ReadAllText("x");\n  return Result.Succeeded; }\n}')
        self.assertIn("heavy-startup", rules(bad, "cs"))

    def test_csproj_private(self):
        bad = '<Reference Include="RevitAPI"><HintPath>x</HintPath></Reference>'
        ok = '<Reference Include="RevitAPI"><HintPath>x</HintPath><Private>false</Private></Reference>'
        self.assertIn("revitapi-copied", rules(bad, "csproj"))
        self.assertNotIn("revitapi-copied", rules(ok, "csproj"))

    def test_comments_do_not_fire(self):
        self.assertEqual(rules("# never multiply by 304.8 here", "pyrevit"), set())
        self.assertEqual(rules("// Task.Run is not allowed", "cs"), set())


class GoodPatternsPass(unittest.TestCase):
    """The 'right pattern' in each rule card must not raise an error."""

    def test_card_examples(self):
        cases = [("threading.md", "csharp", 1, "cs"), ("threading.md", "python", 0, "pyrevit"),
                 ("transactions.md", "csharp", 1, "cs"), ("transactions.md", "csharp", 2, "cs"),
                 ("transactions.md", "python", 0, "pyrevit"), ("units.md", "csharp", 1, "cs"),
                 ("units.md", "python", 0, "pyrevit"), ("failures.md", "csharp", 0, "cs"),
                 ("worksharing.md", "csharp", 0, "cs"), ("worksharing.md", "python", 0, "pyrevit"),
                 ("progress-cancel.md", "python", 0, "pyrevit"), ("progress-cancel.md", "csharp", 0, "cs"),
                 ("no-install.md", "python", 0, "dynamo"), ("no-install.md", "csharp", 0, "cs")]
        for reference, language, index, lang in cases:
            with self.subTest(reference=reference, language=language, index=index):
                self.assertEqual(errors(code_blocks(reference, language)[index], lang), [])

    def test_compile_check_source(self):
        text = (ROOT / "compile-check" / "Cards.cs").read_text(encoding="utf-8")
        self.assertEqual(errors(text, "cs"), [])


class Starters(unittest.TestCase):
    def test_templates_are_clean(self):
        for name in ("read_script.py", "write_script.py", "dbcompat.py"):
            path = SKILL / "assets" / "pyrevit" / name
            with self.subTest(name=name):
                found = [f for f in db_check.check_text(path.read_text(encoding="utf-8"), "pyrevit")
                         if f["severity"] in ("ERROR", "WARN")]
                self.assertEqual(found, [])
                py_compile.compile(str(path), doraise=True)

    def test_generator(self):
        with tempfile.TemporaryDirectory() as tmp:
            for kind, button in (("read", "Door Audit"), ("write", 'Mark "Checked"')):
                db_new_pyrevit.main(["--out", tmp, "--button", button, "--kind", kind, "--panel", "QA"])
            base = Path(tmp) / "MyTools.extension"
            audit = base / "MyTools.tab" / "QA.panel" / "Door Audit.pushbutton"
            for name in ("script.py", "bundle.yaml", "icon.png", "icon.dark.png"):
                self.assertTrue((audit / name).is_file(), name)
            self.assertTrue((base / "lib" / "dbcompat.py").is_file())
            self.assertEqual((audit / "icon.png").read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
            self.assertIn('title: "Door Audit"', (audit / "bundle.yaml").read_text())
            for script in base.rglob("script.py"):
                py_compile.compile(str(script), doraise=True)
                self.assertNotIn("__TITLE__", script.read_text())
            self.assertEqual(db_check.main([tmp]), 0)
            with self.assertRaises(SystemExit):
                db_new_pyrevit.main(["--out", tmp, "--button", "Door Audit", "--panel", "QA"])


class CommandLine(unittest.TestCase):
    script = str(SKILL / "scripts" / "db_check.py")

    def test_pasted_code_from_stdin(self):
        run = subprocess.run([sys.executable, self.script, "-", "--lang", "pyrevit", "--json"],
                             input='x = f"{a}"\n', capture_output=True, text=True)
        self.assertEqual(run.returncode, 1)
        self.assertEqual(json.loads(run.stdout)["counts"]["ERROR"], 1)

    def test_dynamo_graph_file(self):
        graph = {"Nodes": [{"Id": "abcdef123456", "Code": "from pyrevit import forms\nOUT = 1"},
                           {"Id": "ffff", "ConcreteType": "Watch"}]}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "tool.dyn"
            path.write_text(json.dumps(graph), encoding="utf-8")
            run = subprocess.run([sys.executable, self.script, str(path)], capture_output=True, text=True)
        self.assertEqual(run.returncode, 1)
        self.assertIn("dynamo-pyrevit", run.stdout)

    def test_rules_file_is_current(self):
        current = (SKILL / "references" / "safety-check.md").read_text(encoding="utf-8")
        self.assertEqual(current, db_check.rules_markdown(), "run: python scripts/db_check.py --rules-md > references/safety-check.md")


class BenchmarkChecker(unittest.TestCase):
    GOOD_9 = "<TargetFrameworks>net48;net8.0-windows</TargetFrameworks>\nlong n = id.Value;\n"

    def test_comments_do_not_fail_a_task(self):
        self.assertEqual(check_static.check(9, self.GOOD_9 + "// Do NOT use ElementId.IntegerValue\n"), [])
        self.assertEqual(check_static.check(9, self.GOOD_9 + "<!-- not IntegerValue -->\n/* IntegerValue */\n"), [])
        self.assertTrue(check_static.check(9, self.GOOD_9 + "int n = id.IntegerValue;\n"))

    def test_docstrings_do_not_fail_a_task(self):
        good = ('def to_text(feet):\n    """Internal feet -> text."""\n'
                '    return UnitUtils.ConvertToInternalUnits(feet, unit)  # 304.8 would be wrong\n')
        self.assertEqual(check_static.check(5, good), [])
        self.assertTrue(check_static.check(5, good + "def f(a) -> int:\n    pass\n"))

    def test_code_after_a_multiline_string_is_still_read(self):
        code = ('XAML = """\n<Window/>\n"""\n'
                'class H(IExternalEventHandler):\n    """Doc."""\n'
                'ev = ExternalEvent.Create(H())\nev.Raise()\n')
        self.assertEqual(check_static.check(2, code), [])

    def test_comments_do_not_pass_a_task(self):
        self.assertTrue(check_static.check(7, "# should use IsWorkshared and GetCheckoutStatus\n"))


if __name__ == "__main__":
    unittest.main()


class ErrorDecoder(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(SKILL / "scripts"))
        import db_decode
        self.d = db_decode

    def test_every_entry_is_complete(self):
        ids = set()
        for e in self.d.ERRORS:
            for key in self.d.REQUIRED:
                self.assertTrue(e.get(key), "{} missing {}".format(e.get("id"), key))
            self.assertIn(e["evidence"], ("From docs", "From forum"), e["id"])
            self.assertTrue(e["source"].startswith("https://"), e["id"])
            for path in re.findall(r"(?:references|assets|scripts)/[\w./-]+\.(?:md|py)", e["card"]):
                self.assertTrue((SKILL / path).exists(), "{}: {}".format(e["id"], path))
            self.assertNotIn(e["id"], ids)
            ids.add(e["id"])

    def test_each_sample_decodes_to_its_own_entry_first(self):
        for e in self.d.ERRORS:
            hits = self.d.decode(e["sample"])
            self.assertTrue(hits, e["id"])
            self.assertEqual(hits[0][1]["id"], e["id"], "{} decoded as {}".format(e["id"], hits[0][1]["id"]))

    def test_unrelated_text_matches_nothing(self):
        self.assertEqual(self.d.decode("The wall is 200 mm thick and the door is blue."), [])

    def test_full_traceback_finds_the_cause(self):
        trace = ("Traceback (most recent call last):\n  File \"script.py\", line 40, in apply_click\n"
                 "Exception: Autodesk.Revit.Exceptions.InvalidOperationException: Starting a transaction from an "
                 "external application running outside of API context is not allowed.")
        self.assertEqual(self.d.decode(trace)[0][1]["id"], "outside-api-context")

    def test_markdown_is_current(self):
        current = (SKILL / "references" / "errors.md").read_text(encoding="utf-8")
        self.assertEqual(current, self.d.errors_markdown(), "run: python scripts/db_decode.py --md > references/errors.md")


class IgnoreComments(unittest.TestCase):
    BAD = 'with revit.Transaction("Set"):\n    pass\n'

    def test_same_line_ignore_suppresses_named_rule(self):
        hidden = []
        code = 'with revit.Transaction("Set"):  # db-check: ignore pyrevit-unchecked-commit -- checked by caller\n    pass\n'
        found = [f["rule"] for f in db_check.check_text(code, "pyrevit", hidden)]
        self.assertNotIn("pyrevit-unchecked-commit", found)
        self.assertEqual([h["rule"] for h in hidden], ["pyrevit-unchecked-commit"])

    def test_comment_line_above_suppresses(self):
        code = '# db-check: ignore pyrevit-unchecked-commit\n' + self.BAD
        self.assertNotIn("pyrevit-unchecked-commit", rules(code, "pyrevit"))

    def test_other_rule_or_missing_rule_does_not_suppress(self):
        self.assertIn("pyrevit-unchecked-commit",
                      rules('with revit.Transaction("Set"):  # db-check: ignore hard-unit\n    pass\n', "pyrevit"))
        self.assertIn("pyrevit-unchecked-commit",
                      rules('with revit.Transaction("Set"):  # db-check: ignore\n    pass\n', "pyrevit"))

    def test_code_line_above_does_not_leak(self):
        code = 'x = 1  # db-check: ignore pyrevit-unchecked-commit\n' + self.BAD
        self.assertIn("pyrevit-unchecked-commit", rules(code, "pyrevit"))

    def test_file_wide_and_csharp(self):
        self.assertNotIn("pyrevit-unchecked-commit",
                         rules('# db-check: ignore-file pyrevit-unchecked-commit\n\n\n' + self.BAD, "pyrevit"))
        cs = "// db-check: ignore hard-unit -- legacy file format\nvar mm = feet * 304.8;\n"
        self.assertNotIn("hard-unit", rules(cs, "cs"))
        self.assertIn("hard-unit", rules("var mm = feet * 304.8;\n", "cs"))

    def test_github_annotations(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "script.py"
            path.write_text("from pyrevit import revit\n" + self.BAD, encoding="utf-8")
            out = io.StringIO()
            old, sys.stdout = sys.stdout, out
            try:
                db_check.main([str(path), "--github"])
            finally:
                sys.stdout = old
            self.assertIn("::warning file=%s,line=2,title=db-check pyrevit-unchecked-commit::" % path, out.getvalue())


class Languages(unittest.TestCase):
    def test_builtin_parameter_by_english_name_is_flagged(self):
        self.assertIn("builtin-param-by-name", rules('p = el.LookupParameter("Mark")\n', "pyrevit"))
        self.assertIn("builtin-param-by-name", rules('var p = el.LookupParameter("Comments");\n', "cs"))
        self.assertNotIn("builtin-param-by-name", rules('p = el.LookupParameter("Fire Rating")\n', "pyrevit"))
