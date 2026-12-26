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
    def test_swallowed_error(self):
        write = "for d in doors:\n    try:\n        p.Set('1')\n    except%s:\n        %s\n"
        for caught in ("", " Exception", " Exception as e"):
            for body in ("pass", "continue"):
                self.assertIn("swallowed-error", rules(write % (caught, body), "pyrevit"))
        self.assertIn("swallowed-error", rules("try:\n    doc.Delete(i)\nexcept: pass\n", "pyrevit"))
        self.assertIn("swallowed-error", rules("try { p.Set(1); }\ncatch { }\n", "cs"))
        self.assertIn("swallowed-error", rules("try { if (a) { doc.Delete(id); } }\ncatch (Exception ex)\n{\n    // later\n}\n", "cs"))
        # reported, narrow, or not a write
        self.assertNotIn("swallowed-error", rules(write % ("", "skipped.append(d)"), "pyrevit"))
        self.assertNotIn("swallowed-error", rules(write % (" KeyError", "pass"), "pyrevit"))
        self.assertNotIn("swallowed-error", rules("try:\n    os.remove(path)\nexcept Exception:\n    pass\n", "pyrevit"))
        self.assertNotIn("swallowed-error", rules("p.Set('1')\ntry:\n    x = 1\nexcept Exception:\n    pass\n", "pyrevit"))
        self.assertNotIn("swallowed-error", rules("try { p.Set(1); }\ncatch (Exception ex) { skipped.Add(id); }\n", "cs"))

    def test_viewport_rules(self):
        self.assertIn("viewport-unchecked", rules("DB.Viewport.Create(doc, s, v, p)\n", "pyrevit"))
        self.assertNotIn("viewport-unchecked", rules(
            "if DB.Viewport.CanAddViewToSheet(doc, s, v):\n    DB.Viewport.Create(doc, s, v, p)\n", "pyrevit"))
        size = "w = (v.CropBox.Max.X - v.CropBox.Min.X) / float(v.Scale)\n"
        self.assertIn("cropbox-size", rules(size + "DB.Viewport.Create(doc, s, v, p)\n", "pyrevit"))
        self.assertNotIn("cropbox-size", rules(size, "pyrevit"))

    def test_forms_members_of_every_release_are_known(self):
        self.assertNotIn("unknown-forms-member", rules("forms.ask_for_number_slider()\nforms.show_balloon('a', 'b')\nx.Visibility = forms.WPF_COLLAPSED\n", "pyrevit"))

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
                 ("no-install.md", "python", 0, "dynamo"), ("no-install.md", "csharp", 0, "cs"),
                 ("picking.md", "csharp", 1, "cs"), ("picking.md", "csharp", 2, "cs"),
                 ("picking.md", "python", 0, "pyrevit"), ("picking.md", "python", 1, "pyrevit"),
                 ("speed.md", "python", 1, "pyrevit"), ("speed.md", "csharp", 0, "cs"),
                 ("data-exchange.md", "python", 1, "pyrevit"), ("data-exchange.md", "python", 2, "pyrevit"),
                 ("data-exchange.md", "csharp", 1, "cs")]
        for reference, language, index, lang in cases:
            with self.subTest(reference=reference, language=language, index=index):
                self.assertEqual(errors(code_blocks(reference, language)[index], lang), [])

    def test_right_patterns_of_new_cards_have_no_warnings_either(self):
        for reference, language, index, lang in [("picking.md", "csharp", 1, "cs"), ("picking.md", "python", 1, "pyrevit"),
                                                 ("speed.md", "python", 1, "pyrevit"), ("speed.md", "csharp", 0, "cs")]:
            with self.subTest(reference=reference, language=language, index=index):
                found = [f["rule"] for f in db_check.check_text(code_blocks(reference, language)[index], lang)
                         if f["severity"] in ("ERROR", "WARN")]
                self.assertEqual(found, [])

    def test_wrong_code_in_the_new_cards_is_caught(self):
        picking = rules(code_blocks("picking.md", "csharp")[0], "cs")
        self.assertIn("pick-wrong-cancel-type", picking)
        speed = rules(code_blocks("speed.md", "python")[0], "pyrevit")
        for rule in ("collector-whole-model", "collector-in-loop", "regenerate-in-loop", "collector-no-filter"):
            self.assertIn(rule, speed)

    def test_cards_12_to_14(self):
        """Families, shared parameters and IFC export: right patterns clean, wrong code caught."""
        for reference in ("families.md", "shared-parameters.md", "ifc-export.md"):
            for language, lang, index in (("csharp", "cs", 1), ("python", "pyrevit", 0)):
                with self.subTest(reference=reference, language=language):
                    found = [f["rule"] for f in db_check.check_text(code_blocks(reference, language)[index], lang)
                             if f["severity"] in ("ERROR", "WARN")]
                    self.assertEqual(found, [])
        self.assertIn("inactive-symbol", rules(code_blocks("families.md", "csharp")[0], "cs"))
        self.assertIn("shared-param-file-changed", rules(code_blocks("shared-parameters.md", "csharp")[0], "cs"))
        self.assertIn("ifc-export-no-transaction", rules(code_blocks("ifc-export.md", "csharp")[0], "cs"))

    def test_card_16(self):
        """Views and sheets: right patterns clean, the crop-box sizing with a Regenerate per view caught."""
        for language, lang, index in (("csharp", "cs", 1), ("python", "pyrevit", 0)):
            with self.subTest(language=language):
                found = [f["rule"] for f in db_check.check_text(code_blocks("views-and-sheets.md", language)[index], lang)
                         if f["severity"] in ("ERROR", "WARN")]
                self.assertEqual(found, [])
        wrong = rules(code_blocks("views-and-sheets.md", "csharp")[0], "cs")
        self.assertTrue({"regenerate-in-loop", "viewport-unchecked", "cropbox-size"} <= wrong, wrong)

    def test_live_model_script(self):
        """The read-only script on the live model page is clean and writes nothing."""
        script = code_blocks("live-model.md", "python")[0]
        self.assertEqual(rules(script, "pyrevit"), set())
        self.assertNotRegex(script, r"Transaction|\.Set\(|\.Delete\(")

    def test_card_csharp_is_mirrored_in_compile_check(self):
        """Every public method in a card's C# is in compile-check/Cards.cs with the same parameters,
        so CI compiles what the cards teach. The no-install page's code runs as a Revit macro instead."""
        norm = lambda text: re.sub(r"\s+", " ", text).strip()
        compiled = norm((ROOT / "compile-check" / "Cards.cs").read_text(encoding="utf-8"))
        for page in sorted((SKILL / "references").glob("*.md")):
            if page.name == "no-install.md":
                continue
            for block in re.findall(r"```csharp\n(.*?)```", page.read_text(encoding="utf-8"), re.S):
                for name, args in re.findall(r"public\s+(?:static\s+)?[\w<>\[\], .]+?\s+(\w+)\s*\(([^)]*)\)", block):
                    with self.subTest(page=page.name, method=name):
                        self.assertIn(norm("%s(%s)" % (name, args)), compiled)

    def test_compile_check_source(self):
        text = (ROOT / "compile-check" / "Cards.cs").read_text(encoding="utf-8")
        self.assertEqual(errors(text, "cs"), [])


class Starters(unittest.TestCase):
    def test_templates_are_clean(self):
        for name in ("read_script.py", "write_script.py", "window_script.py", "dbcompat.py", "dbui.py", "dbcsv.py"):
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
            self.assertTrue((base / "lib" / "dbcsv.py").is_file())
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
            self.assertIn(e["evidence"], ("From docs", "From forum", "Ran in IronPython 2.7.12", "Reproduced in a build"), e["id"])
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

    def test_error_text_as_argument(self):
        import contextlib
        import io
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = self.d.main(["Starting a transaction from an external application running outside of API context is not allowed"])
        self.assertEqual(code, 0)
        self.assertIn("outside-api-context", out.getvalue())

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


class Picking(unittest.TestCase):
    PICK_CS = "var r = uidoc.Selection.PickObject(ObjectType.Element);\n"

    def test_pick_without_cancel_handling_is_flagged(self):
        self.assertIn("pick-no-cancel", rules(self.PICK_CS, "cs"))
        self.assertIn("pick-no-cancel", rules('p = uidoc.Selection.PickPoint("Pick a point")\n', "pyrevit"))
        self.assertIn("pick-no-cancel", rules("refs = uidoc.Selection.PickObjects(ObjectType.Element)\n", "dynamo"))

    def test_handled_pick_and_pyrevit_helper_are_accepted(self):
        handled = ("try { " + self.PICK_CS + " }\n"
                   "catch (Autodesk.Revit.Exceptions.OperationCanceledException) { return Result.Cancelled; }\n")
        self.assertEqual(rules(handled, "cs"), set())
        python = ("from Autodesk.Revit.Exceptions import OperationCanceledException\ntry:\n"
                  "    r = uidoc.Selection.PickObject(ObjectType.Element)\nexcept OperationCanceledException:\n    pass\n")
        self.assertNotIn("pick-no-cancel", rules(python, "pyrevit"))
        self.assertNotIn("pick-no-cancel", rules('el = revit.pick_element("Pick a wall")\n', "pyrevit"))

    def test_system_exception_type_is_an_error(self):
        wrong = "using System;\ntry { " + self.PICK_CS + " }\ncatch (OperationCanceledException) { }\n"
        self.assertIn("pick-wrong-cancel-type", rules(wrong, "cs"))
        self.assertNotIn("pick-wrong-cancel-type",
                         rules("try { await work; }\ncatch (OperationCanceledException) { }\n", "cs"),
                         "task cancellation in a file with no pick is correct code")
        with_using = "using Autodesk.Revit.Exceptions;\n" + wrong.replace("using System;\n", "")
        self.assertNotIn("pick-wrong-cancel-type", rules(with_using, "cs"))
        alias = "using Cancelled = Autodesk.Revit.Exceptions.OperationCanceledException;\n" + wrong
        self.assertNotIn("pick-wrong-cancel-type", rules(alias, "cs"))


class Speed(unittest.TestCase):
    def test_collector_read_without_any_filter(self):
        self.assertIn("collector-no-filter", rules("els = DB.FilteredElementCollector(doc).ToElements()\n", "pyrevit"))
        self.assertIn("collector-no-filter", rules("var n = new FilteredElementCollector(doc).GetElementCount();\n", "cs"))
        self.assertNotIn("collector-no-filter", rules("col = DB.FilteredElementCollector(doc)\n", "pyrevit"))

    def test_whole_model_collector(self):
        whole = "els = DB.FilteredElementCollector(doc).WhereElementIsNotElementType().ToElements()\n"
        self.assertIn("collector-whole-model", rules(whole, "pyrevit"))
        self.assertIn("collector-whole-model",
                      rules("var all = new FilteredElementCollector(doc)\n    .WhereElementIsNotElementType();\n", "cs"))

    def test_narrowed_collectors_are_accepted(self):
        ok = [("els = (DB.FilteredElementCollector(doc)\n       .OfCategory(DB.BuiltInCategory.OST_Doors)\n"
               "       .WhereElementIsNotElementType()\n       .ToElements())\n", "pyrevit"),
              ("col = DB.FilteredElementCollector(doc)\ncol.OfClass(DB.Wall)\n", "pyrevit"),
              ("col = DB.FilteredElementCollector(doc).WhereElementIsNotElementType()\ncol.WherePasses(f)\n", "pyrevit"),
              ("c = DB.FilteredElementCollector(doc, doc.ActiveView.Id)\nx = list(c.WhereElementIsNotElementType())\n",
               "pyrevit"),
              ("var walls = new FilteredElementCollector(doc)\n    .OfClass(typeof(Wall))\n    .Cast<Wall>()\n"
               "    .ToList();\n", "cs")]
        for code, lang in ok:
            with self.subTest(code=code):
                self.assertEqual({r for r in rules(code, lang) if r.startswith("collector")}, set())

    def test_collector_and_regenerate_inside_a_loop(self):
        python = ("for d in doors:\n    lv = DB.FilteredElementCollector(doc).OfClass(DB.Level).ToElements()\n"
                  "    doc.Regenerate()\n")
        self.assertTrue({"collector-in-loop", "regenerate-in-loop"} <= rules(python, "pyrevit"))
        cs = ("foreach (var d in doors)\n{\n    var lv = new FilteredElementCollector(doc).OfClass(typeof(Level));\n"
              "    doc.Regenerate();\n}\n")
        self.assertTrue({"collector-in-loop", "regenerate-in-loop"} <= rules(cs, "cs"))

    def test_per_view_collector_in_a_loop_and_single_regenerate_are_accepted(self):
        per_view = "for s in sheets:\n    x = DB.FilteredElementCollector(doc, s.Id).OfClass(DB.Viewport)\n"
        self.assertNotIn("collector-in-loop", rules(per_view, "pyrevit"))
        once = "for d in doors:\n    d.Pinned = True\ndoc.Regenerate()\n"
        self.assertNotIn("regenerate-in-loop", rules(once, "pyrevit"))


class CsvHelper(unittest.TestCase):
    """assets/pyrevit/dbcsv.py, in the plain Python branch. The IronPython branch is run by hand: TESTING.md."""

    def setUp(self):
        sys.path.insert(0, str(SKILL / "assets" / "pyrevit"))
        import dbcsv
        self.dbcsv = dbcsv

    def test_round_trip_keeps_text_exactly(self):
        rows = [["UniqueId", "Mark", "Comments"],
                ["a-1", "001", 'T\u00fcr, "A"\nline2\n\nline4 \u65e5\u672c'],
                ["a-2", "", "=1+1"], ["a-3", "x;y", " padded "]]
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "doors.csv")
            self.dbcsv.write_csv(path, rows)
            raw = Path(path).read_bytes()
            self.assertEqual(raw.count(b"\xef\xbb\xbf"), 1, "the UTF-8 mark must appear once, at the start")
            self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
            self.assertEqual(self.dbcsv.read_csv(path), rows)

    def test_reads_what_excel_saves_with_a_decimal_comma(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "excel.csv"
            path.write_bytes("UniqueId;Mark;H\r\na-1;D1;2,5\r\n;;\r\n".encode("utf-8"))
            self.assertEqual(self.dbcsv.read_csv(str(path)), [["UniqueId", "Mark", "H"], ["a-1", "D1", "2,5"]])

    def test_refuses_a_file_that_is_not_utf8(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ansi.csv"
            path.write_bytes("Id;Mark\r\n123;T\u00fcr\r\n".encode("cp1252"))
            with self.assertRaises(ValueError) as caught:
                self.dbcsv.read_csv(str(path))
            self.assertIn("CSV UTF-8", str(caught.exception))

    def test_columns_by_header_and_missing_cells(self):
        found, missing = self.dbcsv.column_map([" Mark", "UniqueId ", "Extra"], ["UniqueId", "Mark", "Comments"])
        self.assertEqual((found, missing), ({"UniqueId": 1, "Mark": 0}, ["Comments"]))
        self.assertIsNone(self.dbcsv.cell(["a", ""], 2))
        self.assertEqual(self.dbcsv.cell(["a", ""], 1), "")


class DynamoInventory(unittest.TestCase):
    GRAPH = {
        "Name": "Set comments", "Description": "", "IsCustomNode": False,
        "Nodes": [
            {"Id": "py1", "ConcreteType": "PythonNodeModels.PythonNode, PythonNodeModels", "NodeType": "PythonScriptNode",
             "Engine": "IronPython2",
             "Code": "from pyrevit import forms\nfor e in IN[0]:\n    x = FilteredElementCollector(doc).OfClass(Level)\n"},
            {"Id": "sel", "ConcreteType": "Dynamo.Nodes.DSModelElementsSelection, DSRevitNodesUI", "NodeType": "ExtensionNode"},
            {"Id": "set", "ConcreteType": "Dynamo.Graph.Nodes.ZeroTouch.DSFunction, DynamoCore", "NodeType": "FunctionNode",
             "FunctionSignature": "Revit.Elements.Element.SetParameterByName@string,var"},
            {"Id": "pkg", "ConcreteType": "Dynamo.Graph.Nodes.CustomNodes.Function, DynamoCore", "NodeType": "FunctionNode",
             "FunctionSignature": "0f0fbf25-7b2f-4b4f-b3a8-6a54c5d7c0b1"},
            {"Id": "xl", "ConcreteType": "Dynamo.Graph.Nodes.ZeroTouch.DSFunction, DynamoCore", "NodeType": "FunctionNode",
             "FunctionSignature": "DSOffice.Data.ExportToExcel@string,string,int,int,var[][],bool,bool"},
        ],
        "NodeLibraryDependencies": [{"Name": "Clockwork for Dynamo 2.x", "Version": "2.3.0", "ReferenceType": "Package",
                                     "Nodes": ["pkg"]}],
        "View": {"Dynamo": {"Version": "2.17.0.3472", "RunType": "Automatic"},
                 "NodeViews": [{"Id": "py1", "Name": "Python Script"}, {"Id": "sel", "Name": "Select Model Elements",
                                                                         "IsSetAsInput": True},
                               {"Id": "pkg", "Name": "Element.SetName"}]},
    }

    def setUp(self):
        import db_dyn
        self.db_dyn = db_dyn

    def test_inventory(self):
        data = self.db_dyn.inventory(json.dumps(self.GRAPH))
        self.assertEqual((data["dynamo_version"], data["revit_year"], data["run_mode"]), ("2.17.0.3472", "2024", "Automatic"))
        self.assertEqual(data["inputs"], ["Select Model Elements"])
        node = data["python_nodes"][0]
        self.assertEqual((node["engine"], node["lines"]), ("IronPython2", 3))
        self.assertIn("dynamo-pyrevit", node["rules"])
        self.assertIn("collector-in-loop", node["rules"])
        self.assertIn("Revit.Elements.Element.SetParameterByName", data["revit_nodes"])
        self.assertIn("DSModelElementsSelection", data["revit_nodes"])
        self.assertEqual(data["custom_nodes"], [{"name": "Element.SetName", "package": "Clockwork for Dynamo 2.x 2.3.0"}])
        notes = " ".join(data["notes"])
        for expected in ("Run mode is Automatic", "IronPython2 engine", "display units", "data-exchange.md", "Package and custom"):
            self.assertIn(expected, notes)

    def test_text_report_and_command_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "tool.dyn"
            path.write_text(json.dumps(self.GRAPH), encoding="utf-8")
            run = subprocess.run([sys.executable, str(SKILL / "scripts" / "db_dyn.py"), str(path)],
                                 capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn("ships with Revit 2024", run.stdout)
            self.assertIn("Clockwork for Dynamo 2.x 2.3.0", run.stdout)
            as_json = subprocess.run([sys.executable, str(SKILL / "scripts" / "db_dyn.py"), str(path), "--json"],
                                     capture_output=True, text=True)
            self.assertNotIn("code", json.loads(as_json.stdout)["python_nodes"][0])

    def test_old_and_broken_files_are_explained(self):
        with self.assertRaises(ValueError) as old:
            self.db_dyn.inventory('<Workspace Version="1.3.4.6666"></Workspace>')
        self.assertIn("Dynamo 1.x", str(old.exception))
        with self.assertRaises(ValueError):
            self.db_dyn.inventory("not a graph")
        with self.assertRaises(ValueError):
            self.db_dyn.inventory('{"Name": "no nodes"}')

    def test_revit_year_for_a_dynamo_version(self):
        for version, year in (("2.5.2.7915", "2021"), ("2.6.1.8786", "2021"), ("2.10.1.3976", "2022"),
                              ("2.12.1.8246", "2022"), ("2.13.1.3887", "2023"), ("2.19.3.6394", "2024"), ("3.0.3.7597", "2025"),
                              ("3.3.2.11986", "2025"), ("3.4.1.7055", "2026"), ("4.0.2.3852", "2027"), ("2.7.0.8544", "")):
            self.assertEqual(self.db_dyn.revit_year(version), year, version)


class NewDecoderEntries(unittest.TestCase):
    def setUp(self):
        import db_decode
        self.d = db_decode

    def first(self, text):
        hits = self.d.decode(text)
        return hits[0][1]["id"] if hits else None

    def test_cancelled_pick(self):
        trace = ("Autodesk.Revit.Exceptions.OperationCanceledException\n"
                 "   at Autodesk.Revit.UI.Selection.Selection.PickObject(ObjectType objectType, String statusPrompt)")
        self.assertEqual(self.first(trace), "pick-cancelled")

    def test_dotnet_task_cancellation_is_not_called_a_pick(self):
        self.assertIsNone(self.first("System.OperationCanceledException: The operation was canceled."))

    def test_collector_and_ambiguous_type(self):
        self.assertEqual(self.first("The collector does not have a filter applied."), "collector-no-filter")
        self.assertEqual(self.first("error CS0104: 'OperationCanceledException' is an ambiguous reference between "
                                    "'Autodesk.Revit.Exceptions.OperationCanceledException' and "
                                    "'System.OperationCanceledException'"), "cancel-type-ambiguous")

    def test_evidence_levels_are_explained_in_the_generated_page(self):
        page = self.d.errors_markdown()
        for level in {e["evidence"] for e in self.d.ERRORS}:
            self.assertIn("`%s`" % level.replace("2024", "<year>"), page)


class ReviewFindings(unittest.TestCase):
    """Cases a fresh reviewer broke the first version of the Phase 2 rules with."""

    def test_words_inside_strings_and_comments_do_not_count(self):
        self.assertEqual(rules('string s = "new FilteredElementCollector(doc).ToElements()";\n'
                               'var m = ".PickObject( x";\n', "cs"), set())
        hidden = ('"""uses .PickObject( and OperationCanceledException"""\n'
                  "r = uidoc.Selection.PickObject(t)  # OperationCanceledException\n")
        self.assertIn("pick-no-cancel", rules(hidden, "pyrevit"))

    def test_unfiltered_collector_read_in_other_ways(self):
        for code, lang in [("foreach (Element e in new FilteredElementCollector(doc)) { }\n", "cs"),
                           ("for e in DB.FilteredElementCollector(doc):\n    pass\n", "pyrevit"),
                           ("x = list(DB.FilteredElementCollector(doc))\n", "pyrevit"),
                           ("var col = new FilteredElementCollector(doc);\nvar a = col.ToElements();\n", "cs"),
                           ("var w = new FilteredElementCollector(doc).OfType<Wall>();\n", "cs")]:
            with self.subTest(code=code):
                self.assertIn("collector-no-filter", rules(code, lang))

    def test_loop_with_a_trailing_comment_and_a_call_as_argument(self):
        self.assertIn("regenerate-in-loop", rules("for d in doors:  # each door\n    doc.Regenerate()\n", "pyrevit"))
        linked = ("foreach (var l in links)\n{\n"
                  "    var c = new FilteredElementCollector(l.GetLinkDocument()).OfClass(typeof(Wall));\n}\n")
        self.assertIn("collector-in-loop", rules(linked, "cs"))

    def test_decoder_does_not_claim_other_ambiguous_names_or_encode_errors(self):
        import db_decode
        line = ("error CS0104: 'Line' is an ambiguous reference between 'Autodesk.Revit.DB.Line' and "
                "'System.Windows.Shapes.Line'")
        self.assertEqual(db_decode.decode(line)[0][1]["id"], "ambiguous-wpf-revit")
        self.assertEqual(db_decode.decode("error CS0104: 'Timer' is an ambiguous reference between "
                                          "'System.Threading.Timer' and 'System.Timers.Timer'"), [])
        self.assertEqual(db_decode.decode("UnicodeEncodeError: 'charmap' codec can't encode character"), [])

    def test_csv_edge_cases(self):
        sys.path.insert(0, str(SKILL / "assets" / "pyrevit"))
        import dbcsv
        source = (SKILL / "assets" / "pyrevit" / "dbcsv.py").read_bytes()
        for path in ("assets/pyrevit/dbcsv.py", "assets/csharp/DbCsv.cs", "scripts/db_dyn.py"):
            self.assertNotIn(b"\xef\xbb\xbf", (SKILL / path).read_bytes(), path + " holds an invisible character")
        self.assertIn(b"\\ufeff", source)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "edge.csv"
            path.write_bytes(b'"a;b;c;d",Mark,"x;y"\r1,2,3\r')
            self.assertEqual(dbcsv.read_csv(str(path)), [["a;b;c;d", "Mark", "x;y"], ["1", "2", "3"]])
            path.write_bytes(b"sep=;\r\nId;Mark\r\n1;A,B\r\n")
            self.assertEqual(dbcsv.read_csv(str(path)), [["Id", "Mark"], ["1", "A,B"]])
            for empty in (b"", b"\xef\xbb\xbf"):
                path.write_bytes(empty)
                self.assertEqual(dbcsv.read_csv(str(path)), [])

    def test_dynamo_inventory_survives_odd_json(self):
        import db_dyn
        for text in ('{"Nodes": [], "View": []}', '{"Nodes": [], "View": {"Dynamo": "x", "NodeViews": 3}}',
                     '{"Nodes": [5], "NodeLibraryDependencies": {"a": 1}}'):
            self.assertEqual(db_dyn.inventory(text)["python_nodes"], [])


class CSharpStarter(unittest.TestCase):
    def test_generator_makes_a_complete_renamed_project(self):
        import db_new_csharp
        with tempfile.TemporaryDirectory() as tmp:
            out = io.StringIO()
            old, sys.stdout = sys.stdout, out
            try:
                db_new_csharp.main(["--out", tmp, "--name", "Door Tools", "--vendor", "A & V <Studio>", "--panel", "QA"])
            finally:
                sys.stdout = old
            project = Path(tmp) / "DoorTools"
            for name in ("DoorTools.csproj", "DoorTools.addin", "App.cs", "Compat.cs", "Tools.cs", "ReportCommand.cs",
                         "WriteCommand.cs", "PickCommand.cs", "ModelessCommand.cs", "Install.cmd",
                         "Theme.cs", "Theme.xaml", "Screens.cs", "Screens/PickList.xaml", "Screens/Progress.xaml", "Screens/Results.xaml",
                         "Screens/Job.xaml", "Job.cs", "JobWindow.cs", "RenameCommand.cs", "NumberCommand.cs",
                         "Properties/launchSettings.json", "Resources/icon32.png", "Resources/icon16.dark.png"):
                self.assertTrue((project / name).is_file(), name)
            for path in project.rglob("*"):
                if path.is_file() and path.suffix != ".png":
                    self.assertNotIn("DbStarter", path.read_text(encoding="utf-8"), path.name)
            import xml.dom.minidom
            xml.dom.minidom.parse(str(project / "DoorTools.csproj"))
            manifest = xml.dom.minidom.parse(str(project / "DoorTools.addin"))
            addin_id = manifest.getElementsByTagName("AddInId")[0].firstChild.data
            self.assertNotEqual(addin_id, "00000000-0000-0000-0000-000000000000")
            self.assertIn(addin_id, out.getvalue())
            self.assertEqual(manifest.getElementsByTagName("VendorDescription")[0].firstChild.data, "A & V <Studio>")
            self.assertEqual(manifest.getElementsByTagName("FullClassName")[0].firstChild.data, "DoorTools.App")
            json.loads((project / "Properties" / "launchSettings.json").read_text(encoding="utf-8"))
            app = (project / "App.cs").read_text(encoding="utf-8")
            self.assertIn('TabName = "Door Tools"', app)
            self.assertIn('PanelName = "QA"', app)
            self.assertIn(b"\r\n", (project / "Install.cmd").read_bytes())
            self.assertEqual(db_check.main([tmp, "--strict"]), 0)
            with self.assertRaises(SystemExit):
                db_new_csharp.main(["--out", tmp, "--name", "Door Tools"])

    def test_names_become_safe_identifiers(self):
        import db_new_csharp
        self.assertEqual(db_new_csharp.identifier("door tools 2"), "DoorTools2")
        self.assertEqual(db_new_csharp.identifier("3D helper"), "Addin3DHelper")
        self.assertEqual(db_new_csharp.identifier("class"), "ClassAddin")
        self.assertEqual(db_new_csharp.identifier("tools"), "ToolsAddin")
        for bad in ("!!!", "x", "\u95e8 \u5de5\u5177"):
            with self.assertRaises(SystemExit):
                db_new_csharp.identifier(bad)
        # A namespace named like a class the starter uses would hide that class and break the build.
        for name, expected in (("Element", "ElementAddin"), ("Text Box", "TextBoxAddin"), ("Window", "WindowAddin"),
                               ("Task Dialog", "TaskDialogAddin"), ("con", "ConAddin"),
                               ("T\u00fcr\u00f6ffner", "Turoffner")):
            self.assertEqual(db_new_csharp.identifier(name), expected)

    def test_installer_has_no_blocks_that_break_on_special_characters(self):
        text = (SKILL / "assets" / "csharp" / "starter" / "Install.cmd").read_text(encoding="ascii")
        self.assertNotRegex(text, r"(?m)^\s*if .*\($", "paths inside ( ) blocks break on a ) in a user name")
        self.assertNotRegex(text, r"-Command \"[^\"]*'%", "paths must reach PowerShell as $env: variables")

    def test_revit_only_leaves_other_code_alone(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "plain.py").write_text('import dataclasses\nx = f"{1}"\n', encoding="utf-8")
            (Path(tmp) / "console.cs").write_text("class P { void M() { Task.Run(() => 1); } }\n", encoding="utf-8")
            (Path(tmp) / "tool.py").write_text('from pyrevit import revit\nx = f"{1}"\n', encoding="utf-8")
            self.assertEqual(db_check.main([tmp]), 1)
            out = io.StringIO()
            old, sys.stdout = sys.stdout, out
            try:
                code = db_check.main([tmp, "--revit-only", "--json"])
            finally:
                sys.stdout = old
            files = [entry["file"] for entry in json.loads(out.getvalue())["files"]]
            self.assertEqual(code, 1)
            self.assertEqual([Path(f).name for f in files], ["tool.py"])

    def test_one_kind_gives_one_button(self):
        import contextlib
        import db_new_csharp
        for kind, command in db_new_csharp.COMMANDS.items():
            with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()) as out:
                db_new_csharp.main(["--out", tmp, "--name", "Sheet Kit", "--kind", kind, "--button", "My \"New\" Tool"])
                project = Path(tmp) / "SheetKit"
                app = (project / "App.cs").read_text(encoding="utf-8")
                self.assertEqual(sorted(p.stem for p in project.glob("*Command.cs")), [command])
                self.assertEqual(app.count("AddButton(panel"), 1)
                self.assertIn('"My\\n\\"New\\" Tool", typeof(%s)' % command, app)
                self.assertIn("class %s" % command, out.getvalue())
                if kind in ("rename", "number"):
                    self.assertIn('>("My \\"New\\" Tool", ', (project / (command + ".cs")).read_text(encoding="utf-8"))

    def test_starter_sources_follow_the_cards(self):
        starter = SKILL / "assets" / "csharp" / "starter"
        for path in starter.glob("*.cs"):
            with self.subTest(file=path.name):
                found = [f["rule"] for f in db_check.check_text(path.read_text(encoding="utf-8"), "cs")]
                self.assertEqual(found, [])
        project = (starter / "DbStarter.csproj").read_text(encoding="utf-8")
        for year, framework in (("2024", "net48"), ("2025", "net8.0-windows"), ("2027", "net10.0-windows")):
            self.assertRegex(project, r"<RevitVersion>%s</RevitVersion><TargetFramework>%s<" % (year, re.escape(framework)))
        self.assertNotIn("--", re.sub(r"<!--|-->", "", project), "a double dash inside an XML comment breaks the file")


ASSETS_DIR = SKILL / "assets" / "pyrevit"


class TestExtension(unittest.TestCase):
    def test_test_extension_builds_with_every_button(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = subprocess.run([sys.executable, str(ROOT / "tools" / "make_test_extension.py"), "--out", tmp],
                                 capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            panel = Path(tmp) / "MyTools.extension" / "MyTools.tab" / "Tests.panel"
            buttons = sorted(p.name for p in panel.iterdir())
            self.assertEqual(len(buttons), 11, buttons)
            a = (panel / "Modeless A.pushbutton" / "script.py").read_text(encoding="utf-8")
            b = (panel / "Modeless B.pushbutton" / "script.py").read_text(encoding="utf-8")
            self.assertEqual(a, b)
            self.assertNotIn("__persistentengine__", a)
            for variant, expected in (("A", "false"), ("B", "true")):
                bundle = panel / ("Modeless " + variant + ".pushbutton") / "bundle.yaml"
                self.assertEqual(re.findall(r"(?m)^  persistent: (true|false)$",
                                            bundle.read_text(encoding="utf-8")), [expected])
            self.assertEqual((panel / "Modeless A.pushbutton" / "ui.xaml").read_bytes(),
                             (panel / "Modeless B.pushbutton" / "ui.xaml").read_bytes())
            self.assertTrue((panel / "Modeless B.pushbutton" / "ui.xaml").is_file())
            self.assertIn("OperationCanceledException", (panel / "Pick Esc Test.pushbutton" / "script.py").read_text())
            extension = Path(tmp) / "MyTools.extension"
            self.assertEqual((extension / "startup.py").read_bytes(), (ASSETS_DIR / "panel_startup.py").read_bytes())
            self.assertTrue((extension / "panel_ui.xaml").is_file())
            for helper in ("dbcompat.py", "dbui.py", "dbcsv.py"):
                self.assertTrue((Path(tmp) / "MyTools.extension" / "lib" / helper).is_file())
            session = (Path(tmp) / "TEST-SESSION.md").read_text(encoding="utf-8")
            for name in buttons:
                self.assertIn(name.replace(".pushbutton", ""), session, "the test steps must cover every button")
            self.assertEqual(db_check.main([tmp]), 0)



class IronPython2Traps(unittest.TestCase):
    """Two faults that raise no error on the author's machine: whole-number division and json.dumps."""

    def test_whole_number_division(self):
        bad = ("items = list(doors)\n"
               "for i, door in enumerate(items):\n"
               "    percent = 100 * i / len(items)\n"
               "half = len(items) / 2\n"
               "share = items.Count / 3\n")
        found = [f["line"] for f in db_check.check_text(bad, "pyrevit") if f["rule"] == "py2-int-division"]
        self.assertEqual(found, [3, 4, 5])

    def test_division_that_keeps_the_fraction_is_clean(self):
        for good in ("percent = 100.0 * done / len(items)",
                     "share = float(done) / len(items)",
                     "half = len(items) // 2",
                     "from __future__ import division\nhalf = len(items) / 2",
                     "half_width = door.Width / 2",                  # a Revit length is a float
                     "def ratio(a, b):\n    return a / b",           # arguments: not known to be whole numbers
                     "total = 0\ntotal = 2.5\nmean = total / 2",     # the name also holds a fraction
                     'path = folder + "/" + name'):
            self.assertNotIn("py2-int-division", rules(good, "pyrevit"), good)

    def test_division_is_not_reported_for_python_3_scripts(self):
        self.assertNotIn("py2-int-division", rules("half = len(items) / 2", "pyrevit-cpython"))

    def test_json_dumps(self):
        self.assertIn("py2-json-dumps", rules("text = json.dumps(settings)", "pyrevit"))
        self.assertIn("py2-json-dumps", rules("json.dump(settings, handle)", "pyrevit"))
        for good in ("settings = json.load(handle)", "settings = json.loads(text)",
                     "text = dbui.to_json(settings)", "# json.dumps fails here", 'note = "json.dumps(x)"'):
            self.assertNotIn("py2-json-dumps", rules(good, "pyrevit"), good)
        self.assertNotIn("py2-json-dumps", rules("text = json.dumps(settings)", "pyrevit-cpython"))

    def test_the_wrong_code_on_the_pyrevit_card_is_caught(self):
        wrong = code_blocks("pyrevit.md", "python")[0]
        self.assertIn("json.dumps", wrong)
        self.assertIn("py2-json-dumps", rules(wrong, "pyrevit"))

    def test_decoder_tells_a_json_failure_from_a_file_failure(self):
        import db_decode

        def first(text):
            return db_decode.decode(text)[0][1]["id"]
        self.assertEqual(first("UnicodeDecodeError: 'unknown' codec can't decode byte 0xfc in position 3: Unable to "
                               "translate bytes [FC] at index 3 from specified code page to Unicode."), "json-dumps-non-ascii")
        self.assertEqual(first('  File "Lib\\json\\encoder.py", line 200, in encode\n'
                               "UnicodeEncodeError: 'ascii' codec can't encode character '\\u4E2D' in position 8: "
                               "ordinal not in range(128)"), "json-dumps-non-ascii")
        self.assertEqual(first("UnicodeEncodeError: 'ascii' codec can't encode character '\\u65E5' in position 9: "
                               "ordinal not in range(128)"), "csv-ascii-encode")
