"""lib/dbjob.py and lib/dbxl.py, and every job starter run as the generator writes it,
against a stand-in for Revit that really rolls back. None of this is a test inside Revit."""
import copy
import sys
import tempfile
import unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace as N
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "db-addin-builder"
sys.path.insert(0, str(SKILL / "assets" / "pyrevit"))
sys.path.insert(0, str(SKILL / "scripts"))
import dbjob  # noqa: E402
import dbxl  # noqa: E402
import dbui  # noqa: E402

STARTERS = SKILL / "assets" / "pyrevit"
RENAME, NUMBER, SHEETS, SET, REPORT, PLACE = (
    (STARTERS / ("job_%s.py" % kind)).read_text(encoding="utf-8").replace("__TITLE__", "Job")
    for kind in ("rename", "number", "sheets", "set", "report", "place"))


class Stop(Exception):
    """forms.alert(exitscript=True) and script.exit()."""


class Plan(unittest.TestCase):
    def test_blocked_items_never_reach_the_plan_order(self):
        entries = dbjob.merge([None, "Owned by Ana", None], ["D-1", "D-2"])
        self.assertEqual([getattr(e, "reason", e) for e in entries], ["D-1", "Owned by Ana", "D-2"])
        with self.assertRaises(ValueError):
            dbjob.merge([None, None], ["only one"])

    def show(self, *args):
        return [getattr(e, "reason", e) for e in dbjob.settle(*args)]

    def test_unique_names(self):
        self.assertEqual(self.show(["a", "b"], ["b", "a"], [1, 1]), ["b", "a"])                 # a swap is fine
        self.assertEqual(self.show(["a", "b"], ["x", "X"], [1, 1]), ["'x' is already used", "'X' is already used"])
        self.assertEqual(self.show(["a", "b"], ["x", "x"], [1, 2]), ["x", "x"])                 # other view type
        self.assertEqual(self.show(["a"], ["Used"], [1], [(1, "used")]), ["'Used' is already used"])
        self.assertEqual(self.show(["a"], ["A"], [1]), ["A"])                                   # only the case
        # b cannot leave, so a cannot take its name
        self.assertEqual(self.show(["a", "b"], ["b", dbjob.Skip("no")], [1, 1]), ["'b' is already used", "no"])

    def test_words(self):
        entries = ["x", None, dbjob.Skip("r"), "y"]
        self.assertEqual(dbjob.summary_text(entries, "view"), "2 views will change. 1 skipped. 1 stays the same.")
        self.assertEqual([r.after for r in dbjob.preview_rows("abcd", "abcd", entries)], ["x", "y", "Skipped: r"])


class Excel(unittest.TestCase):
    def test_cells(self):
        self.assertEqual(dbxl.cell_text(2, 101.0), ("101", None))
        self.assertEqual(dbxl.cell_text(2, 1.5), ("1.5", None))
        self.assertIn("date", dbxl.cell_text(3, 46024.0)[1])

    def test_headings(self):
        cells = [[("Drawing list", None)], [("Sheet  NAME ", None), ("number", None)], [("Plan", None), ("A-1", None)],
                 [("", None), ("", None)], [("Roof", None)]]
        rows = dbxl.to_rows(cells, {"number": ["Sheet Number", "Number"], "name": ["Sheet Name"]})
        self.assertEqual([(r["number"], r["name"], r.line) for r in rows], [("A-1", "Plan", 3), ("", "Roof", 5)])
        with self.assertRaisesRegex(ValueError, "Sheet Number"):
            dbxl.to_rows(cells, {"number": ["Sheet Number"]})

    def test_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "list.csv"
            path.write_text('Number;Name\n001;T\u00fcr\n;\n\n5;"a\nb"\n6;c\n', encoding="utf-8-sig")
            rows = dbxl.read_table(str(path), {"n": ["Number"], "t": ["Name"]})
            self.assertEqual((rows[0]["n"], rows[0]["t"]), ("001", "T\u00fcr"))
            self.assertEqual([r.line for r in rows], [2, 5, 6])                 # the row numbers Excel shows


# --- a stand-in for Revit -----------------------------------------------------------------------

class Id(object):
    InvalidElementId = None

    def __init__(self, value):
        self.Value = value

    def __eq__(self, other):
        return isinstance(other, Id) and other.Value == self.Value

    def __hash__(self):
        return hash(self.Value)


Id.InvalidElementId = Id(-1)


class Param(object):
    IsReadOnly = False

    def __init__(self, element, key):
        self.element, self.key = element, key

    def AsString(self):
        return self.element.data.get(self.key)

    def Set(self, text):
        if text == "refuse":
            return False
        self.element.data[self.key] = text
        return True


class NameValue(object):
    """Element.Name works on an element and as Element.Name.GetValue(element)."""
    def __get__(self, element, owner):
        return element.data["name"] if element is not None else N(GetValue=lambda e: e.data["name"])

    def __set__(self, element, text):
        same = [e for e in element.Document.elements if e is not element and type(e) is type(element)
                and getattr(e, "ViewType", 0) == getattr(element, "ViewType", 0)]
        if isinstance(element, View) and text.lower() in [e.Name.lower() for e in same]:
            raise ValueError("Name must be unique.")
        element.data["name"] = text


class Element(object):
    Name = NameValue()
    DesignOption = SuperComponent = None
    IsTemplate = False

    def __init__(self, doc, id_number, name="", **data):
        self.Document, self.Id, self.data = doc, Id(id_number), dict(data, name=name)
        self.GroupId, self.LevelId = Id.InvalidElementId, Id.InvalidElementId
        doc.elements.append(self)

    def HasPhases(self):
        return False

    def get_Parameter(self, key):
        return Param(self, key)

    def get_BoundingBox(self, _view):
        return N(Min=N(X=float(self.Id.Value), Y=0.0))


class Door(Element):
    pass


class Room(Element):
    """In IronPython .Name cannot be read on rooms and types."""
    @property
    def Name(self):
        raise AttributeError("Name")


class View(Element):
    ViewType = "FloorPlan"


class TitleBlock(Element):
    FamilyName = "A1"


class Sheet(View):
    ViewType = "DrawingSheet"

    @property
    def SheetNumber(self):
        return self.data["number"]

    @SheetNumber.setter
    def SheetNumber(self, text):
        if text in [e.data.get("number") for e in self.Document.elements]:
            raise ValueError("Sheet number is already in use.")
        self.data["number"] = text

    @staticmethod
    def Create(doc, _block):
        return Sheet(doc, 900 + len(doc.elements), "Unnamed", number="new")


class Doc(object):
    IsReadOnly = IsWorkshared = IsDetached = False

    def __init__(self):
        self.elements, self.log = [], []

    def GetElement(self, _id):
        return None


class Transaction(object):
    level = "transaction"
    answer = "Committed"

    def __init__(self, doc, name=""):
        self.doc, self.open = doc, False

    def Start(self):
        self.open = True
        self.before = [(e, copy.copy(e.data)) for e in self.doc.elements]

    def HasStarted(self):
        return True

    def HasEnded(self):
        return not self.open

    def Commit(self):
        self.open = False
        self.doc.log.append(self.level + " commit")
        if self.answer != "Committed":
            self.back()
        return self.answer

    def RollBack(self):
        self.open = False
        self.doc.log.append(self.level + " rollback")
        self.back()

    def back(self):
        self.doc.elements[:] = [e for e, _data in self.before]
        for e, data in self.before:
            e.data = data

    def GetFailureHandlingOptions(self):
        return N(SetFailuresPreprocessor=lambda collector: None)

    def SetFailureHandlingOptions(self, options):
        pass


class SubTransaction(Transaction):
    level = "part"


class Collector(object):
    def __init__(self, doc):
        self.found = list(doc.elements)

    def OfClass(self, kind):
        self.found = [e for e in self.found if isinstance(e, kind)]
        return self

    OfCategory = OfClass

    def WhereElementIsNotElementType(self):
        return self

    WhereElementIsElementType = WhereElementIsNotElementType

    def __iter__(self):
        return iter(self.found)


class Generate(unittest.TestCase):
    def test_older_helpers_are_updated_and_any_tooltip_runs(self):
        import contextlib
        import io
        import db_new_pyrevit
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()) as out:
            lib = Path(tmp) / "MyTools.extension" / "lib"
            lib.mkdir(parents=True)
            (lib / "dbui.py").write_text("OLD = 1\n", encoding="utf-8")
            db_new_pyrevit.main(["--out", tmp, "--button", "A", "--kind", "rename", "--tooltip", 'Sets "Checked"'])
            self.assertIn("class PreviewRow", (lib / "dbui.py").read_text(encoding="utf-8"))
            self.assertEqual((lib / "dbui.py.bak").read_text(encoding="utf-8"), "OLD = 1\n")
            self.assertIn("Updated lib/dbui.py", out.getvalue())
            script = next(Path(tmp).rglob("script.py")).read_text(encoding="utf-8")
            compile(script, "script.py", "exec")


class Report(unittest.TestCase):
    def test_tables_links_and_a_check_that_fails(self):
        import dbreport
        printed = []
        output = N(set_title=lambda t: None, print_md=printed.append,
                   print_table=lambda rows, columns: printed.append((columns, rows)),
                   linkify=lambda ids, title=None: title or "link %s" % ids)
        fake = {"pyrevit": ModuleType("pyrevit"), "dbcompat": ModuleType("dbcompat")}
        fake["dbcompat"].environment_note = lambda: ""
        fake["pyrevit"].__dict__.update(
            revit=N(doc=N(IsFamilyDocument=False, IsWorkshared=True, Title="A_1")), forms=None,
            script=N(get_output=lambda: output, get_logger=lambda: N(debug=lambda t: None)))
        with patch.dict(sys.modules, fake):
            dbreport.show("Health", [("Many", ["Name"], lambda: [("a|b", list(range(60))), ("c", 7), ("d", None)]),
                                     ("Bad", ["Name"], lambda: 1 // 0), ("None", ["Name"], lambda: [])])
        self.assertIn((["Check", "Found"], [["Many", 3], ["Bad", "Could not check"], ["None", 0]]), printed)
        self.assertIn((["Name", "Select"], [["a&#124;b", "Select 50 of 60"], ["c", "link 7"], ["d", ""]]), printed)
        self.assertIn("None found.", printed)


class Layout(unittest.TestCase):
    def test_rows_and_what_does_not_fit(self):
        import dbsheet
        area = (0, 0, 10, 10)
        self.assertEqual(dbsheet.arrange([(4, 3), (4, 5), (4, 2)], area, [], 1), [(0, 7), (5, 5), (0, 2)])
        self.assertEqual(dbsheet.arrange([(11, 1), (2, 2)], area, [], 1), [None, (0, 8)])       # the next one still goes in
        self.assertEqual(dbsheet.arrange([(4, 4)], area, [(0, 5, 10, 10)], 1), [(0, 0)])         # below what is in the way
        self.assertEqual(dbsheet.arrange([(4, 4)], area, [(0, 0, 10, 10)], 1), [None])

    def test_never_overlaps(self):
        import random
        import dbsheet
        dice = random.Random(16)
        for _round in range(4000):
            area, gap = (1.0, 2.0, 1 + dice.uniform(1, 4), 2 + dice.uniform(1, 3)), dice.choice([0, 0.03, 0.2])
            sizes = [(dice.uniform(0.05, 2), dice.uniform(0.05, 1.5)) for _i in range(dice.randint(1, 12))]
            taken = []
            for _i in range(dice.randint(0, 4)):
                x, y = dice.uniform(0, 5), dice.uniform(0, 5)
                taken.append((x, y, x + dice.uniform(0, 2), y + dice.uniform(0, 1)))
            boxes = list(taken)
            for (w, h), spot in zip(sizes, dbsheet.arrange(sizes, area, taken, gap)):
                if spot is None:
                    continue
                new = (spot[0], spot[1], spot[0] + w, spot[1] + h)
                self.assertTrue(new[0] >= area[0] - 1e-6 and new[1] >= area[1] - 1e-6
                                and new[2] <= area[2] + 1e-6 and new[3] <= area[3] + 1e-6)
                for b in boxes:
                    self.assertFalse(new[0] < b[2] + gap - 1e-6 and new[2] > b[0] - gap + 1e-6
                                     and new[1] < b[3] + gap - 1e-6 and new[3] > b[1] - gap + 1e-6)
                boxes.append(new)

    def test_names_sort_as_people_count(self):
        import dbsheet
        self.assertEqual(sorted(["Level 10", "Level 2", "2 East", "level 1"], key=dbsheet.natural),
                         ["2 East", "level 1", "Level 2", "Level 10"])


class Finish(unittest.TestCase):
    def test_every_kind_is_clean_and_packed(self):
        import contextlib
        import io
        import zipfile
        import db_finish
        import db_new_pyrevit
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()) as out:
            for kind in db_new_pyrevit.JOBS:
                db_new_pyrevit.main(["--out", tmp, "--button", "Tool " + kind, "--kind", kind])
            self.assertEqual(db_finish.main([tmp]), 0)
            names = zipfile.ZipFile(str(Path(tmp) / "MyTools.zip")).namelist()
            self.assertIn("MyTools.extension/lib/dbjob.xaml", names)
            script = Path(tmp) / "MyTools.extension/MyTools.tab/Tools.panel/Tool set.pushbutton/script.py"
            self.assertNotIn("__", script.read_text(encoding="utf-8").replace("__init__", ""))
            script.write_text("from pyrevit import DB\nt = DB.Transaction(doc, f'x')\n", encoding="utf-8")
            (Path(tmp) / "MyTools.zip").unlink()
            self.assertEqual(db_finish.main([tmp]), 1)
            self.assertFalse((Path(tmp) / "MyTools.zip").exists())
        self.assertIn("0 error(s), 0 warning(s), 0 note(s)", out.getvalue())
        self.assertIn("dbjob.run(TITLE", out.getvalue())


class Run(unittest.TestCase):
    def setUp(self):
        self.doc = Doc()
        self.results, self.alerts, self.owned = [], [], None

    def modules(self, values, scope):
        test, doc = self, self.doc

        class Schedule(View):
            pass
        def take(_doc, ids):
            test.borrowed = True
            return [i for i in ids if i.Value not in test.taken]
        checkout = N(GetCheckoutStatus=lambda d, i: "Other" if i.Value in test.other else "Free",
                     GetModelUpdatesStatus=lambda d, i: "U" if i.Value in test.stale and test.borrowed else "Current",
                     GetWorksharingTooltipInfo=lambda d, i: N(Owner="Ana"),
                     CheckoutElements=take)
        DB = N(Element=Element, View=View, ViewSchedule=Schedule, ViewSheet=Sheet, ElementId=Id, FamilyInstance=Door,
               Transaction=Transaction, SubTransaction=SubTransaction, TransactionStatus=N(Committed="Committed"),
               FilteredElementCollector=Collector, WorksharingUtils=checkout, CheckoutStatus=N(OwnedByOtherUser="Other"),
               ModelUpdatesStatus=N(UpdatedInCentral="U", DeletedInCentral="D"), IFailuresPreprocessor=object,
               FailureSeverity=N(Warning="W"), FailureProcessingResult=N(Continue="C"),
               BuiltInCategory=N(OST_Doors=Door, OST_TitleBlocks=TitleBlock),
               BuiltInParameter=N(ALL_MODEL_MARK="mark", ALL_MODEL_INSTANCE_COMMENTS="comments"),
               NamingUtils=N(IsValidName=lambda text: not set(text) & set("{}[]|;<>?`~\\:")))

        def alert(text, **options):
            test.alerts.append(text)
            if options.get("exitscript"):
                raise Stop()

        def leave():
            raise Stop()

        def window(title, names, old, check, inputs, noun, plural, verb, settings):
            given = dict((f.key, f.options[0][1] if isinstance(f, dbjob.Choice) else f.default) for f in inputs)
            given.update(values)
            self.entries = check(given)
            return N(show_dialog=lambda: None, accepted=self.entries)

        class NetList(list):
            Add = list.append

        class ListOf(object):
            def __getitem__(self, _kind):
                return NetList
        fake = {"pyrevit": ModuleType("pyrevit"), "System": ModuleType("System"),
                "System.Collections": ModuleType("c"), "System.Collections.Generic": ModuleType("g"),
                "dbcompat": ModuleType("dbcompat"), "dbresult": __import__("dbresult")}
        fake["System.Collections.Generic"].List = ListOf()
        fake["dbcompat"].id_value = lambda i: i.Value
        fake["dbcompat"].environment_note = lambda: ""
        fake["dbcompat"].name_of = lambda e: e.data["name"]
        self.selected = []
        fake["pyrevit"].__dict__.update(
            DB=DB, HOST_APP=None, script=N(exit=leave, get_logger=lambda: N(debug=lambda t: None)),
            revit=N(doc=doc, uidoc=N(Selection=N(GetElementIds=lambda: [])),
                    get_selection=lambda: N(set_to=self.selected.extend)),
            forms=N(alert=alert, pick_file=lambda **k: self.path))

        def result(title, text, rows, noun="element", plural=None, note=""):
            self.results.append((text, [(r.name, r.reason) for r in rows], note))
            return []
        return [patch.dict(sys.modules, fake), patch.object(dbjob, "make_window", window),
                patch("dbresult.show", result), patch.object(dbui, "choose_scope", lambda *a, **k: (scope, "selection")),
                patch("dbpick.choose", lambda question, rows, **k: [r.value for r in rows if r.can_tick])]

    other = taken = stale = ()
    borrowed = False
    path = ""

    def go(self, code, values=None, scope=None):
        patches = self.modules(values or {}, scope)
        for p in patches:
            p.start()
        try:
            exec(compile(code, "starter", "exec"), {"__name__": "__main__"})
        except Stop:
            pass
        finally:
            for p in reversed(patches):
                p.stop()

    def test_rename_views(self):
        a, b, c = (View(self.doc, i, n) for i, n in ((1, "Level 1"), (2, "Level 2"), (3, "{3D}")))
        template = View(self.doc, 4, "Level T")
        template.IsTemplate = True
        self.go(RENAME, {"find": "level", "replace": "L", "prefix": "A-", "case": False})
        self.assertEqual([v.Name for v in (a, b, c, template)], ["A-L 1", "A-L 2", "{3D}", "Level T"])
        self.assertEqual(self.results[0][0], "Renamed 2 views. Skipped 1.")
        self.assertIn("does not allow", self.results[0][1][0][1])
        self.assertEqual(self.doc.log[-1], "transaction commit")

    def test_one_refused_name_gets_its_old_name_back(self):
        """Revit can refuse a name for a reason the plan does not know."""
        a, b = View(self.doc, 1, "one"), View(self.doc, 2, "two")
        real = NameValue.__set__

        def strict(prop, element, text):
            if text == "X-one":
                raise ValueError("no")
            real(prop, element, text)
        with patch.object(NameValue, "__set__", strict):
            self.go(RENAME, {"prefix": "X-"})
        self.assertEqual([a.Name, b.Name], ["one", "X-two"])
        self.assertEqual(self.results[0][:2], ("Renamed 1 view. Skipped 1.", [("one", "Revit refused 'X-one'")]))

    def test_number_doors(self):
        doors = [Door(self.doc, i, "Door", mark=m) for i, m in enumerate(["D-101", "", None, "D-103A", " ", ""], 1)]
        doors[4].GroupId = Id(77)
        self.go(NUMBER, scope=doors)
        self.assertEqual([d.data["mark"] for d in doors], ["D-101", "D-104", "D-105", "D-103A", " ", "D-106"])
        self.assertEqual(self.results[0][:2], ("Numbered 3 doors. Skipped 1.", [("Door [5]", "In a group - edit the group")]))
        doors[1].data["mark"] = ""
        self.go(NUMBER, {"gaps": True}, scope=doors)
        self.assertEqual(doors[1].data["mark"], "D-102")
        doors[1].data["mark"] = ""
        with self.assertRaises(dbjob.Problem):
            self.go(NUMBER, {"start": "abc"}, scope=doors)

    def test_nothing_in_the_scope(self):
        for code in (NUMBER, SET):
            self.go(code, scope=[])
            self.assertIn("in the selection", self.alerts[-1])

    def test_set_a_parameter(self):
        doors = [Door(self.doc, i, "Door", comments=c) for i, c in enumerate(["", "Done"], 1)]
        self.go(SET, {"value": "Done"}, scope=doors)
        self.assertEqual([d.data["comments"] for d in doors], ["Done", "Done"])
        self.assertEqual(self.results[0][0], "Changed 1 door. Skipped 0.".replace("door", "element"))

    def test_an_empty_box_does_not_empty_the_parameter(self):
        doors = [Door(self.doc, 1, "Door", comments="Keep")]
        with self.assertRaises(dbjob.Problem):
            self.go(SET, scope=doors)
        self.assertEqual(doors[0].data["comments"], "Keep")
        self.go(SET, {"clear": True}, scope=doors)
        self.assertEqual(doors[0].data["comments"], "")

    def test_rooms_have_a_name_too(self):
        rooms = [Room(self.doc, 1, "Lobby", comments="")]
        self.go(SET, {"value": "x"}, scope=rooms)
        self.assertEqual(rooms[0].data["comments"], "x")

    def test_changed_in_central_is_seen_after_borrowing(self):
        self.doc.IsWorkshared, self.stale = True, (2,)
        doors = [Door(self.doc, i, "Door", comments="") for i in (1, 2)]
        self.go(SET, {"value": "x"}, scope=doors)
        self.assertEqual([d.data["comments"] for d in doors], ["x", ""])
        self.assertIn("Reload Latest", self.results[0][1][0][1])
        with patch.object(Transaction, "answer", "RolledBack"), patch.object(SubTransaction, "answer", "Committed", create=True):
            self.go(SET, {"value": "y"}, scope=doors)
        self.assertIn("stay borrowed", self.results[-1][2])

    def test_a_name_with_braces_survives_a_refusal(self):
        """{3D} cannot be typed again, so an item only gets a temporary name when another one needs its name."""
        view, other = View(self.doc, 1, "{3D}"), View(self.doc, 2, "b")
        real = NameValue.__set__

        def strict(prop, element, text):
            if set(text) & set("{}!"):
                raise ValueError("no")
            real(prop, element, text)
        with patch.object(NameValue, "__set__", strict):
            self.go(RENAME, {"find": "{3D}", "replace": "x!", "prefix": ""})
        self.assertEqual([view.Name, other.Name], ["{3D}", "b"])
        self.assertIn("Revit refused", self.results[0][1][0][1])

    def test_swapped_names(self):
        a, b = View(self.doc, 1, "A-"), View(self.doc, 2, "A-A-")
        code = RENAME.replace("dbjob.run(", "swap = {'A-': 'A-A-', 'A-A-': 'A-'}\ndbjob.run(").replace(
            "TITLE, views, plan,", "TITLE, views, lambda items, values: [swap[v.Name] for v in items],")
        self.go(code)
        self.assertEqual([a.Name, b.Name], ["A-A-", "A-"])

    def test_workshared_doors(self):
        self.doc.IsWorkshared, self.other, self.taken = True, (1,), (2,)
        doors = [Door(self.doc, i, "Door", mark="") for i in (1, 2, 3)]
        self.go(NUMBER, scope=doors)
        self.assertEqual([d.data["mark"] for d in doors], ["", "", "D-102"])
        self.assertEqual(self.results[0][1], [("Door [1]", "Owned by Ana"), ("Door [2]", "Could not be borrowed")])
        self.assertIn("Synchronize", self.results[0][2])

    def test_sheets_from_a_list(self):
        Sheet(self.doc, 1, "Old", number="A-1")
        TitleBlock(self.doc, 2, "Metric")
        with tempfile.TemporaryDirectory() as tmp:
            self.path = str(Path(tmp) / "list.csv")
            Path(self.path).write_text("Sheet Number,Sheet Name\na-1,X\nA-2,Plan\nA-2,Twice\nA-3,\nA-4,Bad{\n001,Roof\n",
                                       encoding="utf-8-sig")
            self.go(SHEETS)
        made = [(e.SheetNumber, e.Name) for e in self.doc.elements if isinstance(e, Sheet)]
        self.assertEqual(made, [("A-1", "Old"), ("A-2", "Plan"), ("001", "Roof")])
        self.assertEqual(self.results[0][0], "Created 2 sheets. Skipped 4.")
        self.assertEqual(len(self.selected), 2)
        self.path = __file__ + ".missing.xlsx"
        with patch.dict(sys.modules, {"xlrd": N(open_workbook=lambda path: open(path))}):
            self.go(SHEETS)
        self.assertIn("could not be read", self.alerts[-1])

    def test_place_views(self):
        """The starter as generated, on a sheet with a title block, a note and views of every awkward kind."""
        test, doc = self, self.doc
        XYZ = lambda x, y, z=0: N(X=x, Y=y, Z=z)

        class Boxed(Element):
            Category = N(Id=Id(-5))

            def get_BoundingBox(self, _view):
                a = self.data["box"]
                return N(Min=XYZ(a[0], a[1]), Max=XYZ(a[2], a[3]))

        class Port(Element):
            Category, label = N(Id=Id(-6)), 0.1

            @staticmethod
            def Create(d, sheet_id, view_id, point):
                view = [e for e in d.elements if e.Id == view_id][0]
                if view.data.get("empty"):
                    return None
                port = Port(d, 500 + len(d.elements), at=(point.X, point.Y), size=view.data["size"])
                port.ViewId, port.SheetId, port.OwnerViewId = view_id, sheet_id, sheet_id
                return port

            @staticmethod
            def CanAddViewToSheet(d, sheet_id, view_id):
                return not any(isinstance(e, Port) and e.ViewId == view_id for e in d.elements)

            def GetBoxCenter(self):
                return XYZ(*self.data["at"])

            def GetBoxOutline(self):
                (x, y), (w, h) = self.data["at"], self.data["size"]
                return N(MinimumPoint=XYZ(x - w / 2, y - h / 2), MaximumPoint=XYZ(x + w / 2, y + h / 2))

            def GetLabelOutline(self):
                low = self.GetBoxOutline().MinimumPoint
                return N(IsEmpty=False, MinimumPoint=XYZ(low.X, low.Y - 0.1), MaximumPoint=XYZ(low.X + 0.3, low.Y))

        class Plan(View):
            CropBoxActive = True

        sheet = Sheet(doc, 1, "Plans", number="A-101")
        sheet.IsPlaceholder, sheet.GetAllRevisionIds = False, lambda: []
        block, note = Boxed(doc, 2, "A1", box=(5, 5, 8, 7)), Boxed(doc, 3, "note", box=(5.1, 6.2, 5.6, 6.8))
        block.Category, block.GetTypeId = N(Id=Id(-1)), lambda: Id(2)
        block.UniqueId = "block"
        for e in (block, note):
            e.OwnerViewId = sheet.Id
        plans = [Plan(doc, 10 + i, "Level %d" % n, size=(0.9, 0.5)) for i, n in enumerate((10, 2, 1))]
        big, empty, open_crop, used = (Plan(doc, 20 + i, n, size=(4, 1)) for i, n in enumerate(("Big", "Empty", "Open", "Used")))
        empty.data["empty"], open_crop.CropBoxActive = True, False
        other = Sheet(doc, 30, "Other", number="A-9")
        Port.Create(doc, other.Id, used.Id, XYZ(0, 0))

        class On(Collector):
            def __init__(self, d, view_id=None):
                self.found = [e for e in d.elements if view_id is None or getattr(e, "OwnerViewId", None) == view_id]

            def OfCategory(self, category):
                self.found = [e for e in self.found if e is block]
                return self
        doc.ActiveView = sheet
        doc.GetElement = lambda i: next(e for e in doc.elements if e.Id == i)
        doc.Regenerate = lambda: None
        shown = {}

        def patched(title, rows, **k):
            shown.update((r.name, r.note) for r in rows)
            return [r.value for r in rows if r.can_tick]
        real = self.modules

        def modules(values, scope):
            patches = real(values, scope)
            fake = patches[0].values if hasattr(patches[0], "values") else patches[0].in_dict
            api = patches[0].values["pyrevit"]
            api.DB.__dict__.update(
                FilteredElementCollector=On, Viewport=Port, ScheduleSheetInstance=type("S", (), {}), ViewPlan=Plan,
                ViewSection=Plan, View3D=Plan, UnitTypeId=N(Millimeters=1), XYZ=type("XYZ", (), {
                    "Zero": XYZ(0, 0), "__new__": staticmethod(lambda cls, x, y, z=0: XYZ(x, y, z))}),
                UnitUtils=N(ConvertToInternalUnits=lambda v, u: v / 304.8), ElementId=type("E", (Id,), {
                    "InvalidElementId": Id(-1), "__init__": lambda s, v: Id.__init__(s, -1 if v is TitleBlock else -2)}))
            api.DB.BuiltInCategory.OST_GuideGrid = "grid"
            api.UI = N(Selection=N(PickBoxStyle=N(Enclosing=0)))
            api.revit.uidoc.Selection.PickBox = lambda style, text: N(Min=XYZ(7.6, 9), Max=XYZ(4, 5.1))
            api.forms.CommandSwitchWindow = N(show=lambda options, message: options[-1])
            api.forms.WarningBar = type("Bar", (), {"__init__": lambda s, title: None, "__enter__": lambda s: s,
                                                    "__exit__": lambda s, *a: None})
            for name in ("Autodesk", "Autodesk.Revit", "Autodesk.Revit.Exceptions"):
                fake[name] = ModuleType(name)
            fake["Autodesk.Revit.Exceptions"].OperationCanceledException = KeyError
            return patches + [patch("dbpick.choose", patched), patch.object(dbui, "Settings", lambda t: N(
                get=lambda k: None, set=lambda k, v: test.saved.append(v)))]
        self.saved, self.modules = [], modules
        self.go(PLACE)
        self.assertEqual(shown["Open"], "Crop region off - turn on Crop View first")
        self.assertEqual(shown["Used"], "Already on A-9")
        self.assertEqual(self.results[0][:2], ("Placed 3 views. Skipped 2.", [
            ("Empty", "Revit could not place it - is the view empty?"), ("Big", "Larger than the free area")]))
        ports = [e for e in doc.elements if isinstance(e, Port) and e.SheetId == sheet.Id]
        self.assertEqual([doc.GetElement(p.ViewId).Name for p in ports], ["Level 1", "Level 2", "Level 10"])
        boxes = [(5.1, 6.2, 5.6, 6.8)]
        for p in ports:                                 # inside the dragged area and clear of the note and each other
            low, high = p.GetBoxOutline().MinimumPoint, p.GetBoxOutline().MaximumPoint
            box = (low.X, low.Y - 0.1, high.X, high.Y)
            self.assertTrue(box[0] >= 5 - 1e-6 and box[1] >= 5.1 - 1e-6 and box[2] <= 7.6 + 1e-6 and box[3] <= 7 + 1e-6)
            for b in boxes:
                self.assertFalse(box[0] < b[2] - 1e-6 and box[2] > b[0] + 1e-6 and box[1] < b[3] - 1e-6 and box[3] > b[1] + 1e-6)
            boxes.append(box)
        self.assertEqual(doc.log.count("transaction rollback"), 1)          # the measuring
        self.assertEqual(len(self.saved), 1)

    def job(self, **options):
        code = "from pyrevit import revit\nimport dbjob\ndbjob.run('Job', revit.doc.elements[:], **OPTIONS)"
        self.go(code.replace("**OPTIONS", "**__import__('test_job').OPTIONS"))

    def test_cancel_refusal_and_errors_keep_the_model(self):
        doors = [Door(self.doc, i, "Door", mark="old") for i in (1, 2)]
        sys.modules.setdefault("test_job", sys.modules[__name__])
        module = sys.modules["test_job"]
        mark = N(plan=lambda items, values: ["new", "refuse"], write=lambda d, new: Param(d, "mark").Set(new))
        module.OPTIONS = dict(plan=mark.plan, write=mark.write, old=lambda d: d.data["mark"], noun="door")
        self.job()
        self.assertEqual([d.data["mark"] for d in doors], ["new", "old"])            # Set returned False
        doors[0].data["mark"] = "old"
        module.OPTIONS["together"] = True                                            # all or nothing
        self.job()
        self.assertEqual([d.data["mark"] for d in doors], ["old", "old"])
        self.assertEqual(self.alerts[-1], "Nothing was changed. Door [2]: Revit refused 'refuse'.")
        with self.assertRaisesRegex(dbjob.Problem, "Door: taken"):
            dbjob.all_or_nothing(["x", dbjob.Skip("taken")], ["Door 1", "Door"])
        del module.OPTIONS["together"]
        doors[1].GroupId = Id(5)
        module.OPTIONS.update(in_groups=True)
        self.job()
        self.assertEqual(self.results[-1][1], [("Door [2]", "Revit refused 'refuse'")])       # tried, not left out
        doors[1].GroupId = Id.InvalidElementId
        doors[0].data["mark"] = "old"
        with patch.object(Transaction, "answer", "RolledBack"), patch.object(SubTransaction, "answer", "Committed", create=True):
            self.job()
        self.assertEqual([d.data["mark"] for d in doors], ["old", "old"])
        self.assertIn("did not keep", self.results[-1][0])
        with patch("dbprogress.run", lambda title, todo, one, **k: one(todo[0])):    # stopped half way
            self.job()
        self.assertEqual([d.data["mark"] for d in doors], ["old", "old"])
        self.assertEqual(self.results[-1][:2], ("Cancelled. No doors were changed.", []))


if __name__ == "__main__":
    unittest.main()
