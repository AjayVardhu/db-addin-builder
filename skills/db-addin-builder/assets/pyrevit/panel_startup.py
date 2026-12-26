# -*- coding: utf-8 -*-
"""A docked panel that sets Comments on the selection (card 15).

Files, in the extension folder (not in a button):
    MyTools.extension/startup.py       this file
    MyTools.extension/panel_ui.xaml    the panel's layout
and one button to open it, with assets/pyrevit/panel_open_script.py as its script.py.

pyRevit runs startup.py when it loads and again on every reload. Revit accepts one registration
per panel id per session, so the panel is registered only when it is not registered yet.
The panel always works on the model that is active when Revit runs the work, and shows its name.
A click never calls the Revit API: it hands the value to an external event (card 1).
Engine: IronPython 2.7 (pyRevit default).
"""
import os.path as op

from pyrevit import DB, HOST_APP, UI, forms, framework

import dbtheme          # lib/dbtheme.py and lib/dbtheme.xaml, copied there by db_new_pyrevit.py

# A new id for every tool, made once:  python -c "import uuid; print(uuid.uuid4())"
# The open button uses the same id.
PANEL_ID = "6f1c2a4e-3b7d-4c55-9a0e-2d8b7f41c9a3"
PANEL_TITLE = "Set Comments"


def first_position():
    """Tabbed behind the Project Browser the first time; Revit remembers where the user moves it.
    pyRevit 6 and later read this; 4.8 and 5 ignore it and Revit picks the place."""
    state = UI.DockablePaneState()
    state.DockPosition = UI.DockPosition.Tabbed
    state.TabBehind = UI.DockablePanes.BuiltInDockablePanes.ProjectBrowser
    return state


def held_by_others(doc, element_id):
    """A colleague owns it, or it changed in central: one such element makes Revit refuse the whole run (card 5)."""
    if not doc.IsWorkshared:
        return False
    if DB.WorksharingUtils.GetCheckoutStatus(doc, element_id) == DB.CheckoutStatus.OwnedByOtherUser:
        return True
    updates = DB.WorksharingUtils.GetModelUpdatesStatus(doc, element_id)
    return updates in (DB.ModelUpdatesStatus.UpdatedInCentral, DB.ModelUpdatesStatus.DeletedInCentral)


def set_comments(uiapp, value):
    """Runs inside Revit's turn, on the model active now."""
    uidoc = uiapp.ActiveUIDocument
    if uidoc is None or uidoc.Document.IsFamilyDocument:
        return "Open a project first. Nothing was changed."
    doc = uidoc.Document
    targets, skipped = [], 0
    for eid in list(uidoc.Selection.GetElementIds()):
        element = doc.GetElement(eid)
        param = element.get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS) if element else None
        if param is None or param.IsReadOnly or param.StorageType != DB.StorageType.String:
            skipped += 1
        elif held_by_others(doc, eid):
            skipped += 1
        elif (param.AsString() or "") != value:
            targets.append(param)
    if not targets:
        return "{}: no selected element needs this change. Nothing was changed.".format(doc.Title)
    t = DB.Transaction(doc, "Set Comments")
    if t.Start() != DB.TransactionStatus.Started:
        return "Revit did not start the edit. Nothing was changed."
    try:
        changed = sum(1 for param in targets if param.Set(value))
        result = t.Commit()
    except Exception:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        raise
    if result != DB.TransactionStatus.Committed:
        return "Revit did not keep the edit. Nothing was changed."
    return "{}: changed {}, skipped {} (no editable Comments, or owned or changed by someone else)".format(
        doc.Title, changed, skipped + len(targets) - changed)


class ApplyHandler(UI.IExternalEventHandler):
    def __init__(self, panel):
        self.panel = panel
        self.pending = None

    def Execute(self, uiapp):
        if self.pending is None:
            return
        try:
            message = set_comments(uiapp, self.pending)
        except Exception:
            message = "Could not finish. Check the selection and try again."
        finally:
            self.pending = None
        uidoc = uiapp.ActiveUIDocument
        self.panel.show_model(uidoc.Document if uidoc is not None else None)
        self.panel.status_tb.Text = message      # Execute runs on Revit's own thread, which owns the panel

    def GetName(self):
        return PANEL_TITLE


class CommentsPanel(forms.WPFPanel):
    panel_id = PANEL_ID
    panel_title = PANEL_TITLE
    panel_source = op.join(op.dirname(__file__), "panel_ui.xaml")
    initial_state = first_position()

    def __init__(self):
        forms.WPFPanel.__init__(self)
        dbtheme.apply(self)
        self.handler = ApplyHandler(self)
        self.ex_event = UI.ExternalEvent.Create(self.handler)    # made while pyRevit loads, in API context
        self.show_model(None)

    def show_model(self, doc):
        """Name the model the panel will act on; disable Apply when there is none."""
        if doc is None or doc.IsFamilyDocument:
            self.model_tb.Text = "Open a project to use this panel."
            self.apply_btn.IsEnabled = False
        else:
            self.model_tb.Text = "Model: " + doc.Title
            self.apply_btn.IsEnabled = self.handler.pending is None

    def apply_click(self, sender, args):
        if self.handler.pending is not None:
            return
        self.handler.pending = self.value_tb.Text              # read the panel now; no Revit calls here
        self.apply_btn.IsEnabled = False
        self.status_tb.Text = "Waiting for Revit..."
        try:
            if self.ex_event.Raise() == UI.ExternalEventRequest.Accepted:
                return
        except Exception:
            pass
        self.handler.pending = None
        self.apply_btn.IsEnabled = True
        self.status_tb.Text = "Revit did not accept Apply. Try again when it is ready."


def on_view_activated(sender, args):
    dbtheme.apply(PANEL)          # Revit's turn: follow a theme change
    PANEL.show_model(args.Document)


def on_document_closing(sender, args):
    PANEL.show_model(None)        # the next ViewActivated names the model that stays open


if not forms.is_registered_dockable_panel(CommentsPanel):
    PANEL = forms.register_dockable_panel(CommentsPanel, default_visible=False)
    HOST_APP.uiapp.ViewActivated += framework.EventHandler[UI.Events.ViewActivatedEventArgs](on_view_activated)
    HOST_APP.app.DocumentClosing += framework.EventHandler[DB.Events.DocumentClosingEventArgs](on_document_closing)
