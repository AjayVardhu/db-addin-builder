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
        self.assertIn("same: 27, DIFFERENT: 0, not tested: 0", [t for _k, t, _w in run.world.told])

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
