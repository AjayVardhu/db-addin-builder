# db-check: skip-file -- a test, not a Revit tool
"""Run assets/pyrevit/panel_startup.py (card 15) with Revit and pyRevit stand-ins. Not a Revit test."""
import runpy
import sys
import unittest
from pathlib import Path
from types import ModuleType
from types import SimpleNamespace as N

SCRIPT = Path(__file__).resolve().parents[1] / "skills" / "db-addin-builder" / "assets" / "pyrevit" / "panel_startup.py"


class Subscribable:
    def __init__(self):
        self.handlers = []

    def __iadd__(self, handler):
        self.handlers.append(handler)
        return self

    def fire(self, args):
        for handler in self.handlers:
            handler(None, args)


class PanelStartup(unittest.TestCase):
    def setUp(self):
        case = self
        self.registered, self.raised, self.writes, self.transactions = {}, [], [], []
        self.raise_outcome = "Accepted"
        self.view_activated, self.doc_closing = Subscribable(), Subscribable()

        class WPFPanel:
            def __init__(self):
                self.model_tb, self.value_tb, self.status_tb = N(Text=""), N(Text=""), N(Text="")
                self.apply_btn = N(IsEnabled=True)

        def is_registered(panel_type):
            return panel_type.panel_id in case.registered

        def register(panel_type, default_visible=True):
            case.assertFalse(default_visible)
            if panel_type.panel_id in case.registered:
                raise RuntimeError("already registered")
            panel = panel_type()
            case.registered[panel_type.panel_id] = panel
            return panel

        class Event:
            def __init__(self, handler):
                self.handler = handler

            def Raise(self):
                if case.raise_outcome == "Accepted":
                    case.raised.append(self.handler)
                return case.raise_outcome

        class Transaction:
            def __init__(self, doc, name):
                case.transactions.append(doc.Title)

            def Start(self):
                return "Started"

            def Commit(self):
                return "Committed"

            def HasStarted(self):
                return True

            def HasEnded(self):
                return True

        pyrevit = ModuleType("pyrevit")
        pyrevit.forms = N(WPFPanel=WPFPanel, is_registered_dockable_panel=is_registered,
                          register_dockable_panel=register)
        pyrevit.UI = N(IExternalEventHandler=object, ExternalEvent=N(Create=Event),
                       DockablePaneState=lambda: N(), DockPosition=N(Tabbed="Tabbed"),
                       DockablePanes=N(BuiltInDockablePanes=N(ProjectBrowser="PB")),
                       ExternalEventRequest=N(Accepted="Accepted"), Events=N(ViewActivatedEventArgs="V"))
        pyrevit.DB = N(BuiltInParameter=N(ALL_MODEL_INSTANCE_COMMENTS="COMMENTS"),
                       StorageType=N(String="String"), Transaction=Transaction,
                       TransactionStatus=N(Started="Started", Committed="Committed"),
                       WorksharingUtils=N(GetCheckoutStatus=lambda doc, eid: "Free"),
                       CheckoutStatus=N(OwnedByOtherUser="Owned"), Events=N(DocumentClosingEventArgs="C"))
        pyrevit.framework = N(EventHandler={"V": lambda f: f, "C": lambda f: f})
        pyrevit.HOST_APP = N(uiapp=N(ViewActivated=self.view_activated), app=N(DocumentClosing=self.doc_closing))
        self.saved = sys.modules.get("pyrevit")
        sys.modules["pyrevit"] = pyrevit
        self.addCleanup(self.restore)

    def restore(self):
        if self.saved is None:
            sys.modules.pop("pyrevit", None)
        else:
            sys.modules["pyrevit"] = self.saved

    def load(self):
        runpy.run_path(str(SCRIPT))
        return list(self.registered.values())[0]

    def doc(self, title, family=False):
        param = N(IsReadOnly=False, StorageType="String", AsString=lambda: "old",
                  Set=lambda value: self.writes.append((title, value)) or True)
        return N(Title=title, IsFamilyDocument=family, IsWorkshared=False,
                 GetElement=lambda eid: N(get_Parameter=lambda key: param if key == "COMMENTS" else None))

    def uiapp(self, doc):
        if doc is None:
            return N(ActiveUIDocument=None)
        return N(ActiveUIDocument=N(Document=doc, Selection=N(GetElementIds=lambda: [1, 2])))

    def test_reload_registers_and_subscribes_once(self):
        panel = self.load()
        self.assertEqual((type(panel).initial_state.DockPosition, type(panel).initial_state.TabBehind),
                         ("Tabbed", "PB"))
        runpy.run_path(str(SCRIPT))            # pyRevit reload runs startup.py again
        self.assertEqual(len(self.registered), 1)
        self.assertEqual(len(self.view_activated.handlers), 1)
        self.assertEqual(len(self.doc_closing.handlers), 1)

    def test_no_model_disables_apply(self):
        panel = self.load()
        self.assertFalse(panel.apply_btn.IsEnabled)
        self.assertIn("Open a project", panel.model_tb.Text)
        self.view_activated.fire(N(Document=self.doc("Family", family=True)))
        self.assertFalse(panel.apply_btn.IsEnabled)

    def test_follows_the_active_model_and_writes_there(self):
        panel = self.load()
        self.view_activated.fire(N(Document=self.doc("A")))
        self.assertEqual(panel.model_tb.Text, "Model: A")
        self.assertTrue(panel.apply_btn.IsEnabled)
        panel.value_tb.Text = "NEW"
        panel.apply_click(None, None)
        self.assertFalse(panel.apply_btn.IsEnabled)
        self.assertEqual(self.writes, [])          # the click itself writes nothing
        b = self.doc("B")
        self.raised.pop().Execute(self.uiapp(b))   # the user switched to B before Revit ran the work
        self.assertEqual(self.transactions, ["B"])
        self.assertEqual(self.writes, [("B", "NEW"), ("B", "NEW")])
        self.assertIn("B: changed 2", panel.status_tb.Text)
        self.assertEqual(panel.model_tb.Text, "Model: B")
        self.assertTrue(panel.apply_btn.IsEnabled)

    def test_refused_request_re_enables(self):
        panel = self.load()
        self.view_activated.fire(N(Document=self.doc("A")))
        self.raise_outcome = "Denied"
        panel.apply_click(None, None)
        self.assertTrue(panel.apply_btn.IsEnabled)
        self.assertIsNone(panel.handler.pending)
        self.assertIn("did not accept", panel.status_tb.Text)

    def test_one_request_at_a_time_and_closing_disables(self):
        panel = self.load()
        self.view_activated.fire(N(Document=self.doc("A")))
        panel.apply_click(None, None)
        panel.apply_click(None, None)
        self.assertEqual(len(self.raised), 1)
        self.doc_closing.fire(N())
        self.assertFalse(panel.apply_btn.IsEnabled)
        self.raised.pop().Execute(self.uiapp(None))  # every model closed before Revit ran it
        self.assertEqual(self.writes, [])
        self.assertIn("Open a project", panel.status_tb.Text)
        self.assertFalse(panel.apply_btn.IsEnabled)


if __name__ == "__main__":
    unittest.main()
