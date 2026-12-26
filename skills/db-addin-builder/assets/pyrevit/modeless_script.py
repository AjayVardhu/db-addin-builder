# -*- coding: utf-8 -*-
"""Set Comments from a window that stays open while the user works in Revit (card 1)."""
# Starter for references/threading.md. Engine: IronPython 2.7 (pyRevit default).
# Button folder: this file as script.py, modeless_ui.xaml as ui.xaml, and a bundle.yaml with
#     engine:
#       persistent: true
# The click never calls the Revit API. It hands the value to an external event, and Revit runs
# ApplyHandler.Execute when it is ready. One Apply at a time; closing the window cancels a queued one.
import json

from pyrevit import DB, EXEC_PARAMS, UI, forms, revit

import dbtheme

TOOL_TITLE = "Set Comments"


def resolved_persistence():
    """The engine setting pyRevit actually used for this command; None when it cannot be read."""
    for get_cfg in (lambda: EXEC_PARAMS.script_runtime_cfgs.EngineConfigs,
                    lambda: EXEC_PARAMS.engine_cfgs):
        try:
            raw = get_cfg()
            for key in ("Persistent", "PersistentEngine", "persistent"):
                value = getattr(raw, key, None)
                if isinstance(value, bool):
                    return value
            value = json.loads(str(raw)).get("persistent")
            if isinstance(value, bool):
                return value
            if hasattr(value, "strip") and value.strip().lower() in ("true", "false"):
                return value.strip().lower() == "true"
        except Exception:
            continue
    return None


class ApplyHandler(UI.IExternalEventHandler):
    def __init__(self, window):
        self.window = window
        self.pending = None

    def Execute(self, uiapp):
        if self.pending is None:
            return
        try:
            if not self.window.closed:
                dbtheme.apply(self.window)                       # Revit's turn: follow a theme change
                self.window.status_tb.Text = set_comments(uiapp, self.window.origin, self.pending)
        except Exception:
            if not self.window.closed:
                self.window.status_tb.Text = "Could not finish Apply. Check the selection and try again."
        finally:
            self.pending = None
            if not self.window.closed:
                self.window.apply_btn.IsEnabled = True

    def GetName(self):
        return TOOL_TITLE


def held_by_others(doc, element_id):
    """A colleague owns it, or it changed in central: one such element makes Revit refuse the whole run (card 5)."""
    if not doc.IsWorkshared:
        return False
    if DB.WorksharingUtils.GetCheckoutStatus(doc, element_id) == DB.CheckoutStatus.OwnedByOtherUser:
        return True
    updates = DB.WorksharingUtils.GetModelUpdatesStatus(doc, element_id)
    return updates in (DB.ModelUpdatesStatus.UpdatedInCentral, DB.ModelUpdatesStatus.DeletedInCentral)


def set_comments(uiapp, origin, value):
    """Runs inside Revit's turn. Writes only to the model the window was opened for."""
    uidoc = uiapp.ActiveUIDocument
    if uidoc is None or not origin.IsValidObject or not origin.Equals(uidoc.Document):
        return "Return to the model this window was opened for. Nothing was changed."
    doc = uidoc.Document
    targets, skipped = [], 0
    ids = list(uidoc.Selection.GetElementIds())
    for eid in ids:
        element = doc.GetElement(eid)
        param = element.get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS) if element else None
        if param is None or param.IsReadOnly or param.StorageType != DB.StorageType.String:
            skipped += 1
        elif held_by_others(doc, eid):
            skipped += 1
        elif (param.AsString() or "") != value:
            targets.append(param)
    if not targets:
        return "No selected element needs this change. Nothing was changed."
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
    if result == DB.TransactionStatus.Pending:
        return "Revit is resolving the edit. Check the values before retrying."
    if result != DB.TransactionStatus.Committed:
        return "Revit did not keep the edit. Nothing was changed."
    return "Changed: {}   Skipped: {} (no editable Comments, or owned or changed by someone else)".format(
        changed, skipped + len(targets) - changed)


class EditorWindow(forms.WPFWindow):
    def __init__(self, xaml_file, origin):
        forms.WPFWindow.__init__(self, xaml_file)
        dbtheme.apply(self)
        self.origin = origin
        self.closed = False
        self.handler = ApplyHandler(self)
        self.ex_event = UI.ExternalEvent.Create(self.handler)    # created here, in the command
        self.Closed += self.on_closed

    def on_closed(self, sender, args):
        self.closed = True
        self.handler.pending = None                               # a queued Apply must not run
        self.ex_event.Dispose()

    def apply_click(self, sender, args):
        if self.closed or self.handler.pending is not None:
            return
        self.handler.pending = self.value_tb.Text                  # read the window now; no Revit calls here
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


def main():
    if revit.doc is None:
        forms.alert("Open a model first.", title=TOOL_TITLE)
        return
    if resolved_persistence() is not True:
        forms.alert("This window needs pyRevit's persistent engine. Add 'engine: persistent: true' to this "
                    "button's bundle.yaml and reload pyRevit. Nothing was changed.", title=TOOL_TITLE)
        return
    EditorWindow("ui.xaml", revit.doc).show()


main()
