"""scripts/db_api.py against the real names of the Revit API (revit_api.xz). None of this is a test inside Revit."""
import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills" / "db-addin-builder" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import db_api  # noqa: E402
import db_finish  # noqa: E402

API = db_api.Api()
HEAD = "from pyrevit import revit, DB, forms, HOST_APP\ndoc = revit.doc\n"
WALLS = "walls = DB.FilteredElementCollector(doc).OfClass(DB.Wall).ToElements()\n"
ROOMS = "rooms = DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_Rooms).ToElements()\n"


def said(code, years=None, head=HEAD):
    trace = db_api.check_python(API, head + code, API.mask(years) if years else None)
    return [text for _level, _line, text in trace.found.values()]


class Lookup(unittest.TestCase):
    def test_years(self):
        self.assertEqual(db_api.lookup(API, "Viewport.LabelOffset"),
                         ["Viewport.LabelOffset : XYZ (read, write)  [2022-2027]"])
        self.assertIn("[2021-2025]", " ".join(db_api.lookup(API, "DB.ElementId.IntegerValue")))

    def test_wrong_name_gives_the_right_owner(self):
        text = "\n".join(db_api.lookup(API, "View.GetBoxOutline"))
        self.assertIn("no member GetBoxOutline", text)
        self.assertIn("exists on: Viewport", text)

    def test_find(self):
        self.assertTrue(any("Viewport.LabelOffset" in line for line in db_api.find(API, ["label", "offset"])))


class Faults(unittest.TestCase):
    def one(self, code, *parts, **more):
        found = said(code, **more)
        self.assertEqual(len(found), 1, found)
        for part in parts:
            self.assertIn(part, found[0])

    def test_type_in_another_namespace(self):
        self.one("r = DB.Room\n", "Autodesk.Revit.DB.Architecture.Room")

    def test_member_found_through_a_chain(self):
        self.one(WALLS + "for w in walls:\n    print(w.WallType.GetCompoundStructure().Layerz)\n", "no member Layerz")

    def test_member_found_through_functions(self):
        self.one(WALLS + "def first():\n    return walls[0]\ndef use(x):\n    return x.Hight\nuse(first())\n", "Wall", "Hight")

    def test_enum_value(self):
        self.one("b = DB.BuiltInParameter.WALL_HEIGHT\n", "no value WALL_HEIGHT")

    def test_write_only_name(self):
        self.one(WALLS + "print(walls[0].WallType.Name)\n", "write only", "GetValue")
        self.one(ROOMS + "print([r.Name for r in rooms])\n", "Room.Name", "write only")

    def test_arguments(self):
        self.one(WALLS + "doc.Delete(walls[0])\n", "Pass its .Id")
        self.one(WALLS + "walls[0].get_Parameter('Mark')\n", "does not take (String)")
        self.one("s = DB.ViewSheet.Create(doc)\n", "does not take 1 argument")
        self.one(WALLS + "doc.Delete([w.Id for w in walls])\n", "List[DB.ElementId]")
        self.one("v = DB.Viewport(doc)\n", "Use Viewport.Create")

    def test_read_only(self):
        self.one(WALLS + "walls[0].Width = 1.0\n", "read only")

    def test_keywords(self):
        self.one("o = DB.Options(ComputeRefs=True)\n", "no argument named ComputeRefs", "ComputeReferences")
        self.clean = lambda code: self.assertEqual(said(code), [])
        self.clean("o = DB.Options(ComputeReferences=True)\n")

    def test_hidden_by_a_try(self):
        for how, level in (("Exception", "ERROR"), ("AttributeError", "WARN")):
            trace = db_api.check_python(API, HEAD + "try:\n    DB.MEPHiddenLineSettings\nexcept %s:\n    pass\n" % how)
            self.assertEqual([found[0] for found in trace.found.values()], [level])

    def test_selection_gives_elements(self):
        self.one("for e in revit.get_selection():\n    e.GetHostedDoorCount()\n", "GetHostedDoorCount")

    def test_strangers_are_named(self):
        trace = db_api.check_python(API, HEAD + "def f(x):\n    x.SetMarkValue(1)\n")
        self.assertIn("SetMarkValue", trace.strangers)
        self.assertTrue(trace.lost)

    def test_missing_import(self):
        self.one("ids = List[DB.ElementId]()\n", "List is used but never imported")
        self.one("t = Transaction(doc, 'Move doors')\n", "never imported")

    def test_years(self):
        code = WALLS + "print(walls[0].Id.IntegerValue)\n"
        self.assertEqual(said(code), [])
        self.assertEqual(said(code, [2022, 2023]), [])
        self.one(code, "obsolete in Revit 2024", years=[2024, 2025])
        self.one(code, "does not exist in Revit 2026", years=[2024, 2026])
        self.assertEqual(API.show(db_api.check_python(API, HEAD + code).fits), "2021-2025")


class NoFalseAlarm(unittest.TestCase):
    def clean(self, code, years=None):
        self.assertEqual(said(code, years), [])

    def test_a_more_exact_type_at_run_time(self):
        self.clean("print(doc.GetElement(x).WallType)\n")

    def test_isinstance(self):
        self.clean("e = doc.GetElement(x)\nif isinstance(e, DB.Wall):\n    print(e.Width)\n")

    def test_both_years_behind_a_test(self):
        code = WALLS + "i = walls[0].Id\nif HOST_APP.is_newer_than(2023):\n    n = i.Value\nelse:\n    n = i.IntegerValue\n"
        self.clean(code, [2022, 2026])
        self.clean(WALLS + "i = walls[0].Id\nn = i.Value if hasattr(i, 'Value') else i.IntegerValue\n", [2022, 2026])
        self.clean(WALLS + "try:\n    n = walls[0].Id.Value\nexcept AttributeError:\n    n = walls[0].Id.IntegerValue\n", [2022, 2026])

    def test_python_values_that_are_converted(self):
        self.clean("from System.Collections.Generic import List\n" + WALLS +
                   "doc.Delete(List[DB.ElementId]([w.Id for w in walls]))\n"
                   "f = DB.CurveLoop.Create([DB.Line.CreateBound(DB.XYZ(0, 0, 0), DB.XYZ(1, 0, 0))])\n")

    def test_unknown_stays_unknown(self):
        self.clean("def f(anything):\n    return anything.Whatever.Next(1)\n")

    def test_a_field_set_from_outside(self):
        self.clean(WALLS + "class Tool(object):\n    def __init__(self):\n        self.id = [0]\n    def run(self):\n"
                   "        return doc.GetElement(self.id)\ntool = Tool()\ntool.id = walls[0].Id\ntool.run()\n")

    def test_none_as_a_value_name(self):
        self.clean("x = DB.StorageType.None\n")

    def test_python_2_code_is_read(self):
        code = "print 'x'\ntry:\n    pass\nexcept Exception, e:\n    print e\n" + WALLS + "print walls[0].Hight\n"
        self.assertEqual(len(said(code)), 1)

    def test_name_with_its_fallback(self):
        self.clean(WALLS + "wt = walls[0].WallType\ntry:\n    n = wt.Name\nexcept AttributeError:\n    n = DB.Element.Name.GetValue(wt)\n"
                   "m = wt.Name if hasattr(wt, 'Name') else DB.Element.Name.__get__(wt)\n")

    def test_lists_and_names_that_change(self):
        self.clean("t = [doc.ActiveView]\nfor i in DB.FilteredElementCollector(doc).OfClass(DB.FamilyInstance):\n    t.append(i)\nfor x in t:\n    print(x.Symbol)\n")
        self.clean("state = doc.ActiveView\ndef change():\n    global state\n    state = None\ndef use():\n    print(state.Width)\n")

    def test_version_in_a_variable(self):
        years = [2021, 2026]
        self.clean("rvt = int(doc.Application.VersionNumber)\ndef idv(i):\n    return i.Value if rvt > 2023 else i.IntegerValue\nidv(doc.ActiveView.Id)\n", years)
        self.clean("new = int(HOST_APP.version) >= 2024\ni = doc.ActiveView.Id\nif new:\n    i.Value\nelse:\n    i.IntegerValue\n", years)
        self.clean("if HOST_APP.is_older_than(2022):\n    forms.alert('Needs 2022', exitscript=True)\nx = DB.Floor.Create\n", years)

    def test_own_code(self):
        with redirect_stdout(io.StringIO()) as out:
            errors = db_api.check(API, [str(SCRIPTS.parent / "assets"), str(ROOT / "revit-tests")])
        self.assertEqual(errors, 0, out.getvalue())
        self.assertIn("exists in Revit 2021-2027", out.getvalue())


class CSharp(unittest.TestCase):
    def test_names(self):
        code = "using Autodesk.Revit.DB;\nclass A { void F() {\n var a = BuiltInParameter.WALL_HEIGHT;\n" \
               " var b = Viewport.Create(d, s, v, p);\n // Viewport.Nothing\n} }\n"
        found, proved, _fits = db_api.check_csharp(API, code)
        self.assertEqual([line for _level, line, _text in found.values()], [3])
        self.assertEqual(proved, 1)


class Finish(unittest.TestCase):
    def test_an_invented_call_is_not_packed(self):
        with tempfile.TemporaryDirectory() as tmp:
            button = Path(tmp) / "T.extension" / "T.tab" / "P.panel" / "B.pushbutton"
            button.mkdir(parents=True)
            (button / "script.py").write_text(HEAD + WALLS + "print(walls[0].Hight)\n", encoding="utf-8")
            with redirect_stdout(io.StringIO()) as out:
                self.assertEqual(db_finish.main([tmp]), 1)
            self.assertIn("Hight", out.getvalue())
            self.assertFalse(list(Path(tmp).glob("*.zip")))


if __name__ == "__main__":
    unittest.main()
