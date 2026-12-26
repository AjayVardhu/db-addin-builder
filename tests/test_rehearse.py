"""scripts/db_rehearse.py: scripts run on the stand-in for Revit (db_model.py). None of this is a test inside Revit."""
import argparse
import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "db-addin-builder" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import db_api  # noqa: E402
import db_finish  # noqa: E402
import db_new_pyrevit  # noqa: E402
import db_rehearse  # noqa: E402

API = db_api.Api()
HEAD = "from pyrevit import revit, DB, UI, forms, script\ndoc = revit.doc\nMARK = DB.BuiltInParameter.ALL_MODEL_MARK\n"
DOORS = "doors = list(DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_Doors).WhereElementIsNotElementType())\n"
FREE = "doors = [d for d in doors if d.Id.Value < 1180]\n"                 # without the trapped ones


def options(**more):
    base = dict(year=2024, answers={}, params={}, file=None, view=None)
    base.update(more)
    return argparse.Namespace(**base)


def rehearse(code, head=HEAD, **more):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "script.py"
        path.write_text(head + code, encoding="utf-8")
        runs, stopped = db_rehearse.rehearse(API, str(path), options(**more))
    return {run.name: (run, found) for run, found in runs}, stopped


def errors(runs):
    return [text for _run, found in runs.values() for level, text in found if level == "ERROR"]


class Faults(unittest.TestCase):
    def found(self, code, part, level="ERROR", **more):
        runs, _stopped = rehearse(code, **more)
        said = [t for _r, found in runs.values() for lev, t in found if lev == level]
        self.assertTrue([t for t in said if part in t], said)
        return runs

    def test_says_changed_when_revit_kept_nothing(self):
        self.found(DOORS + FREE + "with revit.Transaction('Mark'):\n    for d in doors:\n        d.get_Parameter(MARK).Set('X' + str(d.Id.Value))\n"
                   "forms.alert('{} doors numbered'.format(len(doors)))\n", "still says: \"7 doors numbered\"")

    def test_colleagues_elements(self):
        self.found(DOORS + "with revit.Transaction('Mark'):\n    for d in doors:\n        d.get_Parameter(MARK).Set('1')\n", "owned by Ana")

    def test_cancel_goes_on(self):
        self.found(DOORS + "p = forms.ask_for_string(prompt='Prefix')\nwith revit.Transaction('Mark'):\n    doors[0].get_Parameter(MARK).Set(str(p))\n",
                   "backed out")

    def test_many_undo_entries(self):
        self.found(DOORS + "for d in doors[:3]:\n    with revit.Transaction('Mark'):\n        d.get_Parameter(MARK).Set('1')\n", "3 entries")

    def test_no_transaction(self):
        self.found(DOORS + "doors[0].get_Parameter(MARK).Set('1')\n", "outside of transaction")

    def test_transaction_left_open(self):
        self.found("t = DB.Transaction(doc, 'x')\nt.Start()\n", "left open")

    def test_half_changed(self):
        self.found(DOORS + "g = DB.TransactionGroup(doc, 'x')\ng.Start()\nfor d in doors[:4]:\n    with revit.Transaction('Mark'):\n"
                   "        d.get_Parameter(MARK).Set('1')\ng.Assimilate()\n", "left open")

    def test_name_of_a_room(self):
        self.found("for r in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_Rooms):\n    print(r.Name)\n", "AttributeError: Name")

    def test_a_wrong_argument_at_run_time(self):
        self.found("t = DB.Transaction(doc, 'x')\nt.Start()\ndoc.Delete([doc.ActiveView.Id])\nt.Commit()\n", "ICollection")

    def test_group_and_selection(self):
        code = DOORS + "with revit.Transaction('Mark'):\n    for d in doors:\n        d.get_Parameter(MARK).Set('1')\n"
        self.found(code, "is in a group", "WARN")
        self.found(code, "it ignored that", "WARN")


class Behaviour(unittest.TestCase):
    def test_a_careful_script_is_clean(self):
        code = DOORS + ("ids = [i.Value for i in revit.uidoc.Selection.GetElementIds()]\n" + FREE +
                        "if ids:\n    doors = [d for d in doors if d.Id.Value in ids]\n"
                        "def free(d):\n    if not doc.IsWorkshared:\n        return True\n"
                        "    if DB.WorksharingUtils.GetCheckoutStatus(doc, d.Id) == DB.CheckoutStatus.OwnedByOtherUser:\n        return False\n"
                        "    return DB.WorksharingUtils.GetModelUpdatesStatus(doc, d.Id) == DB.ModelUpdatesStatus.CurrentWithCentral\n"
                        "doors = [d for d in doors if free(d)]\n"
                        "t = DB.Transaction(doc, 'Mark')\nt.Start()\ntry:\n    for d in doors:\n        d.get_Parameter(MARK).Set('A-' + str(d.Id.Value))\n"
                        "    kept = t.Commit() == DB.TransactionStatus.Committed\nexcept Exception:\n    t.RollBack()\n    kept = False\n"
                        "forms.alert('Changed %d' % len(doors) if kept else 'Nothing was changed.')\n")
        runs, stopped = rehearse(code)
        self.assertIsNone(stopped)
        self.assertEqual(errors(runs), [])
        self.assertEqual(len(runs["normal model"][0].changed), 7)
        self.assertEqual(runs["Revit refuses the change"][0].changed, [])

    def test_the_questions_for_revit_have_the_expected_answers_here(self):
        path = SCRIPTS.parents[2] / "revit-tests" / "compare_script.py"
        run = db_rehearse.Run(API, str(path), options(), "normal model")
        self.assertIsNone(run.problem, run.problem)
        self.assertEqual(run.changed, [])
        self.assertIn("same: 28, DIFFERENT: 0, not tested: 0", [t for _k, t, _w in run.world.told])

    def test_deleting_a_pinned_element_warns(self):
        runs, _stopped = rehearse("wall = [w for w in DB.FilteredElementCollector(doc).OfClass(DB.Wall) if w.Pinned][0]\n"
                                  "with revit.Transaction('Delete wall'):\n    doc.Delete(wall.Id)\n")
        self.assertEqual(runs["normal model"][0].world.warning_dialogs, 1)

    def test_a_window_that_stays_open(self):
        assets = SCRIPTS.parent / "assets" / "pyrevit"
        with tempfile.TemporaryDirectory() as tmp:
            script = (assets / "modeless_script.py").read_text(encoding="utf-8")
            Path(tmp, "ui.xaml").write_text((assets / "modeless_ui.xaml").read_text(encoding="utf-8"), encoding="utf-8")
            Path(tmp, "bundle.yaml").write_text("engine:\n  persistent: true\n", encoding="utf-8")
            Path(tmp, "script.py").write_text(script, encoding="utf-8")
            runs, stopped = db_rehearse.rehearse(API, str(Path(tmp, "script.py")), options())
            self.assertIsNone(stopped)
            self.assertEqual([t for _r, found in runs for level, t in found if level == "ERROR"], [])
            self.assertEqual(len(runs[0][0].changed), 3)
            # the usual mistake: the click itself opens the transaction
            wrong = script.replace("if self.ex_event.Raise() == UI.ExternalEventRequest.Accepted:", "set_comments(__revit__, self.origin, 'x')\n            if True:")
            Path(tmp, "script.py").write_text(wrong.replace("        except Exception:\n            pass\n        self.handler.pending = None", "        finally:\n            pass"), encoding="utf-8")
            runs, _stopped = db_rehearse.rehearse(API, str(Path(tmp, "script.py")), options())
            self.assertIn("outside of API context", " ".join(t for _r, found in runs for _l, t in found))

    def test_python_2(self):
        runs, _stopped = rehearse("print 7 / 2\nprint 7 / 2.0\nprint unicode('x')\n")
        self.assertEqual([t for _k, t, _w in runs["normal model"][0].world.told], ["3", "3.5", "x"])

    def test_the_year_decides(self):
        code = "print(doc.ActiveView.Id.IntegerValue)\n"
        self.assertEqual(errors(rehearse(code)[0]), [])
        self.assertTrue(errors(rehearse(code, year=2026)[0]))

    def test_unknown_behaviour_stops_and_cannot_be_hidden(self):
        runs, stopped = rehearse("try:\n    doc.AutoJoinElements()\nexcept Exception:\n    pass\nprint('went on')\n")
        self.assertIn("Document.AutoJoinElements", str(stopped.problem))
        self.assertEqual(runs["normal model"][0].world.told, [])

    def test_no_files_programs_or_network(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "x.txt"
            for code in ("open(%r, 'w').write('x')\n" % str(target), "import os\nos.system('echo x')\n", "import os\nos.remove(%r)\n" % __file__,
                         "import socket\nsocket.create_connection(('127.0.0.1', 9))\n"):
                self.assertIsNotNone(rehearse(code)[1], code)
            self.assertFalse(target.exists())
        self.assertTrue(Path(__file__).exists())

    def test_nothing_is_left_behind(self):
        before = set(sys.modules)
        rehearse(DOORS)
        self.assertEqual({m for m in set(sys.modules) - before if m.split(".")[0] in ("pyrevit", "clr", "System", "Autodesk", "wpf")}, set())


class OutsideReview(unittest.TestCase):
    """The findings of the outside review of 26 December 2026: correct code that was called wrong, and faults that were missed."""

    def clean(self, code, **more):
        runs, stopped = rehearse(code, **more)
        self.assertIsNone(stopped, stopped and stopped.problem)
        self.assertEqual(errors(runs), [])
        return [t for _k, t, _w in runs["normal model"][0].world.told]

    def test_star_import_in_every_year(self):
        for year in API.years:
            with self.subTest(year):
                self.clean("from Autodesk.Revit.DB import *\nfrom Autodesk.Revit.UI import *\nfrom Autodesk.Revit.DB.Architecture import *\n", year=year)

    def test_pick_until_esc_ends(self):
        said = self.clean("n = 0\nwhile True:\n    try:\n        revit.uidoc.Selection.PickObject(UI.Selection.ObjectType.Element, 'Next, Esc to finish')\n"
                          "    except Exception:\n        break\n    n += 1\nprint(n)\n")
        self.assertEqual(said, ["3"])

    def test_a_loop_without_end_is_stopped(self):
        import db_model
        kept, db_model.LIMIT = db_model.LIMIT, 1
        try:
            self.assertIn("still running", str(rehearse("while True:\n    pass\n")[1].problem))
        finally:
            db_model.LIMIT = kept

    def test_python_2(self):
        said = self.clean("import sys, StringIO, ConfigParser\nd = {'a': 1}\nk = d.keys()\nk.sort()\nprint d.has_key('a'), d.items()[0], [v for v in d.itervalues()]\n"
                          "m = ['b', None, 'a']\nm.sort()\nprint m\nm.sort(cmp=lambda a, b: -cmp(a, b))\nprint m[0]\nprint >>sys.stderr, 'x'\n"
                          "n = 4\nn /= 3\nprint n\ng = (i for i in [7])\nprint g.next()\nprint 'a %s' % (\n    1,)\nprint 0777\n"
                          "PATH = 'C:\\Users\\new'\nprint PATH\nprint DB.BuiltInCategory.OST_Doors.value__\n")
        self.assertEqual(said, ["True ('a', 1) [1]", "[None, 'a', 'b']", "b", "x", "1", "7", "a 1", "511", "C:\\Users", "ew", "-2000023"])

    def test_python_3_stays_python_3(self):
        self.assertEqual(self.clean("print(next(map(str, [1])), 7 / 2)\n", head="#! python3\nfrom pyrevit import DB\n"), ["1 3.5"])

    def test_names(self):
        said = self.clean("t = DB.FilteredElementCollector(doc).OfClass(DB.WallType).FirstElement()\nif t:\n    print(DB.Element.Name.__get__(t))\n"
                          "for r in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_Rooms):\n    print(DB.Element.Name.GetValue(r))\n    break\n")
        self.assertEqual(said, ["Generic - 200mm", "Office 1.01"])

    def test_not_the_scripts_fault(self):
        for code in ("from rpw import db\n", "'x'.no_such_thing()\n", "try:\n    doc.AutoJoinElements()\nexcept:\n    pass\n"):
            self.assertIsNotNone(rehearse(code)[1], code)

    def test_disposed_transaction_and_temporary_files(self):
        runs, _stopped = rehearse("import tempfile, os\nopen(os.path.join(tempfile.gettempdir(), 'a.txt'), 'w').write('x')\n"
                                  "with DB.Transaction(doc, 'x') as t:\n    t.Start()\n    raise ValueError('x')\n")
        self.assertFalse([t for t in errors(runs) if "left open" in t])
        self.assertIn("ValueError", errors(runs)[0])

    def test_an_optional_answer_is_no_error(self):
        code = DOORS + FREE + ("note = forms.ask_for_string(prompt='Note (optional)') or ''\nif not doc.IsWorkshared:\n    t = DB.Transaction(doc, 'x')\n    t.Start()\n"
                               "    try:\n        doors[0].get_Parameter(MARK).Set('A9' + note)\n        t.Commit()\n    except Exception:\n        t.RollBack()\n")
        self.assertEqual(errors(rehearse(code)[0]), [])

    def test_a_number_for_a_text(self):
        runs, _stopped = rehearse(DOORS + FREE + "t = DB.Transaction(doc, 'x')\nt.Start()\nn = 0\nfor d in doors:\n    n += 1\n    d.get_Parameter(MARK).Set(n)\n"
                                  "if t.Commit() == DB.TransactionStatus.Committed:\n    forms.alert('%d doors numbered' % n)\n")
        self.assertIn("Set(Int32) on 'Mark'", errors(runs)[0])

    def test_none_is_written(self):
        runs, _stopped = rehearse(DOORS + FREE + "p = forms.ask_for_string(prompt='Prefix')\nwith revit.Transaction('x'):\n    doors[0].get_Parameter(MARK).Set('{}1'.format(p))\n")
        self.assertTrue([t for t in errors(runs) if "wrote 'None1'" in t], errors(runs))

    def test_second_look(self):
        said = self.clean("import itertools, string, sys\nfrom itertools import izip\nd = {'a': 2, 'b': 3}\nprint sorted(d.items(), key=lambda (k, v): (-v, k))[0][0]\n"
                          "print `1`, string.zfill('7', 3), sys.maxint > 0, list(izip([1], [2]))\nexec 'z = 3'\nprint z\n"
                          "try:\n    raise ValueError('bad')\nexcept Exception as ex:\n    print ex.message\nm = [3, 1]\nm.sort(lambda a, b: cmp(a, b))\nprint m\n"
                          "print map(lambda (a, b), c=1: a + b + c, [(1, 2)])\n")
        self.assertEqual(said, ["b", "1 007 True [(1, 2)]", "3", "bad", "[1, 3]", "[4]"])
        self.assertFalse(hasattr(sys, "maxint"))
        self.assertIsNotNone(rehearse("n = [i for i in range(3)]\nprint i\n")[1])
        self.assertTrue(errors(rehearse("print 'Door ' + 5\n")[0]))

    def test_an_error_the_script_hides(self):
        runs, _stopped = rehearse("w = DB.FilteredElementCollector(doc).OfClass(DB.Wall).FirstElement()\ntry:\n    w.GetFinishFaces()\n"
                                  "except Exception as ex:\n    forms.alert('Could not finish: {}'.format(ex))\n")
        self.assertIn("hides an error", errors(runs)[0])

    def test_scope_of_two_categories_and_room_name(self):
        said = self.clean("import dbui, dbcompat\nfound, words = dbui.choose_scope('T', category=[DB.BuiltInCategory.OST_Doors, DB.BuiltInCategory.OST_Windows])\n"
                          "if found is not None:\n    print(len(found), words)\nr = DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_Rooms).FirstElement()\n"
                          "if r:\n    print(dbcompat.room_name(r))\n", head="from __future__ import print_function\n" + HEAD)
        self.assertEqual(said, ["14 whole model", "Office"])

    def test_real_numbers(self):
        said = self.clean("print(len([e for e in DB.FilteredElementCollector(doc).WhereElementIsNotElementType() if e.Category and e.Category.Id.IntegerValue == -2000023]))\n")
        self.assertEqual(said, ["12"])

    def test_unreadable_is_never_clean(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "script.py"
            path.write_text(HEAD + "def (:\n", encoding="utf-8")
            for run in (lambda: db_rehearse.main([str(path)]), lambda: db_api.main(["check", str(path)]), lambda: db_api.main(["check", str(path) + "x"])):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(run(), 1)
                self.assertNotIn("Everything proved", out.getvalue())


class Starters(unittest.TestCase):
    def test_every_starter_in_every_situation(self):
        with tempfile.TemporaryDirectory() as tmp:
            table = Path(tmp) / "list.csv"
            table.write_text("Sheet Number,Sheet Name\nB201,New\nA101,Exists\nB202,\n", encoding="utf-8")
            for kind in ("rename", "number", "set", "sheets", "place", "report", "read", "write", "window"):
                with self.subTest(kind):
                    with contextlib.redirect_stdout(io.StringIO()):
                        db_new_pyrevit.main(["--out", tmp + "/" + kind, "--button", "Tool", "--kind", kind])
                    path = next(Path(tmp, kind).rglob("script.py"))
                    runs, stopped = db_rehearse.rehearse(API, str(path), options(file=str(table), view="A103"))
                    runs = {run.name: (run, found) for run, found in runs}
                    self.assertIsNone(stopped, stopped and stopped.problem)
                    self.assertFalse([r.name for r, _f in runs.values() if r.stopped])
                    self.assertEqual(errors(runs), [])
                    self.assertEqual(bool(runs["normal model"][0].changed), kind not in ("report", "read"))

    def test_finish_stops_a_tool_that_does_not_tell_the_truth(self):
        with tempfile.TemporaryDirectory() as tmp:
            button = Path(tmp) / "T.extension" / "T.tab" / "P.panel" / "B.pushbutton"
            button.mkdir(parents=True)
            (button / "script.py").write_text(HEAD + DOORS + FREE + "with revit.Transaction('Mark doors'):\n    for d in doors:\n"
                                              "        d.get_Parameter(MARK).Set('1')\nforms.alert('Done')\n", encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(db_finish.main([tmp]), 1)
                self.assertIn("still says", out.getvalue())
                self.assertEqual(db_finish.main([tmp, "--no-rehearsal"]), 0)


if __name__ == "__main__":
    unittest.main()
