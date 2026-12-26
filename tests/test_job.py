"""lib/dbjob.py and lib/dbxl.py, and the examples of references/quick-build.md run as they are printed there,
against a stand-in for Revit that really rolls back. None of this is a test inside Revit."""
import copy
import re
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

EXAMPLES = re.findall(r"```python\n(.*?)```", (SKILL / "references" / "quick-build.md").read_text(encoding="utf-8"), re.S)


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
            path.write_text("Number;Name\n001;T\u00fcr\n", encoding="utf-8-sig")
            row, = dbxl.read_table(str(path), {"n": ["Number"], "t": ["Name"]})
            self.assertEqual((row["n"], row["t"]), ("001", "T\u00fcr"))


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


class Run(unittest.TestCase):
    def setUp(self):
        self.doc = Doc()
        self.results, self.alerts, self.owned = [], [], None

    def modules(self, values, scope):
        test, doc = self, self.doc

        class Schedule(View):
            pass
        checkout = N(GetCheckoutStatus=lambda d, i: "Other" if i.Value in test.other else "Free",
                     GetModelUpdatesStatus=lambda d, i: "Current",
                     GetWorksharingTooltipInfo=lambda d, i: N(Owner="Ana"),
                     CheckoutElements=lambda d, ids: [i for i in ids if i.Value not in test.taken])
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

    other = taken = ()
    path = ""

    def go(self, code, values=None, scope=None):
        patches = self.modules(values or {}, scope)
        for p in patches:
            p.start()
        try:
            exec(compile(code, "quick-build.md", "exec"), {"__name__": "__main__"})
        except Stop:
            pass
        finally:
            for p in reversed(patches):
                p.stop()

    def test_rename_views(self):
        a, b, c = (View(self.doc, i, n) for i, n in ((1, "Level 1"), (2, "Level 2"), (3, "{3D}")))
        template = View(self.doc, 4, "Level T")
        template.IsTemplate = True
        self.go(EXAMPLES[0], {"find": "level", "replace": "L", "prefix": "A-", "case": False})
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
            self.go(EXAMPLES[0], {"prefix": "X-"})
        self.assertEqual([a.Name, b.Name], ["one", "X-two"])
        self.assertEqual(self.results[0][:2], ("Renamed 1 view. Skipped 1.", [("one", "Revit refused 'X-one'")]))

    def test_number_doors(self):
        doors = [Door(self.doc, i, "Door", mark=m) for i, m in enumerate(["D-101", "", None, "D-103A", " ", ""], 1)]
        doors[4].GroupId = Id(77)
        self.go(EXAMPLES[1], scope=doors)
        self.assertEqual([d.data["mark"] for d in doors], ["D-101", "D-104", "D-105", "D-103A", " ", "D-106"])
        self.assertEqual(self.results[0][:2], ("Numbered 3 doors. Skipped 1.", [("Door [5]", "In a group - edit the group")]))
        doors[1].data["mark"] = ""
        self.go(EXAMPLES[1], {"gaps": True}, scope=doors)
        self.assertEqual(doors[1].data["mark"], "D-102")
        doors[1].data["mark"] = ""
        with self.assertRaises(dbjob.Problem):
            self.go(EXAMPLES[1], {"start": "abc"}, scope=doors)

    def test_workshared_doors(self):
        self.doc.IsWorkshared, self.other, self.taken = True, (1,), (2,)
        doors = [Door(self.doc, i, "Door", mark="") for i in (1, 2, 3)]
        self.go(EXAMPLES[1], scope=doors)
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
            self.go(EXAMPLES[2])
        made = [(e.SheetNumber, e.Name) for e in self.doc.elements if isinstance(e, Sheet)]
        self.assertEqual(made, [("A-1", "Old"), ("A-2", "Plan"), ("001", "Roof")])
        self.assertEqual(self.results[0][0], "Created 2 sheets. Skipped 4.")
        self.assertEqual(len(self.selected), 2)
        self.path = __file__ + ".missing.xlsx"
        self.go(EXAMPLES[2])
        self.assertIn("could not be read", self.alerts[-1])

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
