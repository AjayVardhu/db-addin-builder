"""Run the actual T4 entry and callbacks with Revit/WPF stand-ins (not a host test)."""
import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as N
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "revit-tests" / "card1_modeless" / "script.py"


class T4(unittest.TestCase):
    SCRIPT = SCRIPT

    def setUp(self):
        self.output, self.alerts, self.queue, self.writes = [], [], [], []
        self.windows, self.transactions = [], []
        self.raise_outcomes = []
        self.path = Path(self.enter_temp()) / "bundle.yaml"
        self.origin = N(Title="A", IsValidObject=True, IsWorkshared=False)
        self.origin.Equals = lambda candidate: candidate is self.origin
        self.origin.GetElement = lambda _id: N(
            get_Parameter=lambda key: self.param if key == "BUILTIN" else self.fail("not built-in"))
        self.param = N(IsReadOnly=False, StorageType="String", AsString=lambda: "old",
                       Set=lambda value: self.writes.append(value) or True)
        self.active = self.origin

    def enter_temp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        return temp.name

    def load(self, expected="true", resolved='{"persistent":true}'):
        self.path.write_text("title: T4\nengine:\n  persistent: " + expected + "\n")
        case = self

        class Window:
            def __init__(self, path):
                self.value_tb, self.status_tb = N(Text=""), N(Text="")
                self.apply_btn = N(IsEnabled=True)

            def show(self):
                case.windows.append(self)

        class CloseEvent:
            def __iadd__(self, callback):
                self.callback = callback
                return self

        Window.Closed = CloseEvent()

        class Event:
            def __init__(self, handler):
                self.handler = handler

            def Raise(self):
                outcome = case.raise_outcomes.pop(0) if case.raise_outcomes else "Accepted"
                if isinstance(outcome, Exception):
                    raise outcome
                if outcome == "Accepted":
                    case.queue.append(self.handler)
                return outcome

            def Dispose(self):
                pass

        class Transaction:
            def __init__(self, doc, _name):
                case.transactions.append(doc)

            def Start(self):
                return "Started"

            def Commit(self):
                return "Committed"

        module = N(EXEC_PARAMS=N(script_runtime_cfgs=N(EngineConfigs=resolved)),
                   DB=N(BuiltInParameter=N(ALL_MODEL_INSTANCE_COMMENTS="BUILTIN"),
                        Transaction=Transaction, StorageType=N(String="String"),
                        TransactionStatus=N(Started="Started", Committed="Committed", Pending="Pending")),
                   UI=N(IExternalEventHandler=object, ExternalEvent=N(Create=Event),
                        ExternalEventRequest=N(Accepted="Accepted")),
                   forms=N(WPFWindow=Window, alert=lambda msg, **kw: self.alerts.append(msg)),
                   revit=N(doc=self.origin), script=N(get_bundle_file=lambda name: self.path))
        with patch.dict(sys.modules, pyrevit=module), patch("builtins.print", side_effect=self.output.append):
            return runpy.run_path(str(self.SCRIPT))

    def apply(self, value):
        window = self.windows[0]
        window.value_tb.Text = value
        window.apply_click(None, None)
        return window

    def dispatch(self):
        self.queue.pop(0).Execute(N(ActiveUIDocument=N(Document=self.active, Selection=N(GetElementIds=lambda: [1]))))

    def test_both_flags_must_match_the_bundle(self):
        self.load(resolved='{"persistent":false}')
        self.assertFalse(self.windows)
        self.assertIn("Do not score", self.alerts[-1])
        self.load(resolved='{}')
        self.assertFalse(self.windows)
        self.load(expected="false", resolved='{"persistent":false}')
        self.assertEqual(len(self.windows), 1)
        self.assertIn("resolved: False", self.output[-1])

    def test_second_apply_cannot_replace_first(self):
        self.load()
        window = self.apply("FIRST")
        self.apply("SECOND")
        self.assertEqual(len(self.queue), 1)
        self.assertFalse(window.apply_btn.IsEnabled)
        self.dispatch()
        self.assertEqual(self.writes, ["FIRST"])
        self.assertEqual(self.transactions, [self.origin])
        self.assertTrue(window.apply_btn.IsEnabled)

    def test_each_rejected_raise_allows_retry(self):
        self.load()
        self.raise_outcomes.extend(["Pending", "Denied", "TimedOut", RuntimeError("test")])
        for value in ("p", "d", "t", "e"):
            window = self.apply(value)
            self.assertTrue(window.apply_btn.IsEnabled)
            self.assertFalse(self.queue)
            self.assertFalse(self.transactions)
        self.apply("RETRY")
        self.dispatch()
        self.assertEqual(self.writes, ["RETRY"])

    def test_model_switch_and_closed_document_do_not_start_transaction(self):
        self.load()
        self.apply("FIRST")
        self.active = N(Title="B", IsWorkshared=False, GetElement=self.origin.GetElement)
        self.dispatch()
        self.active = self.origin
        self.origin.IsValidObject = False
        self.apply("SECOND")
        self.dispatch()
        self.assertFalse(self.transactions)

    def test_close_cancels_queued_apply(self):
        self.load()
        w = self.apply("FIRST")
        w.on_closed(None, None)
        self.dispatch()
        self.assertFalse(self.writes)
        self.assertFalse(self.transactions)

    def test_no_op_and_workshared_use_no_transaction(self):
        self.load()
        self.apply("old")
        self.dispatch()
        self.origin.IsWorkshared = True
        self.apply("NEW")
        self.dispatch()
        self.assertFalse(self.transactions)


class ModelessStarter(T4):
    """The same callbacks for the starter in assets/pyrevit/modeless_script.py."""
    SCRIPT = Path(__file__).resolve().parents[1] / "skills" / "db-addin-builder" / "assets" / "pyrevit" / "modeless_script.py"

    def test_both_flags_must_match_the_bundle(self):
        self.load(resolved='{"persistent":false}')
        self.assertFalse(self.windows)
        self.assertIn("persistent engine", self.alerts[-1])
        self.load(resolved='{"persistent":true}')
        self.assertEqual(len(self.windows), 1)

    def test_no_op_and_workshared_use_no_transaction(self):
        self.load()
        self.apply("old")
        self.dispatch()
        self.assertFalse(self.transactions)
