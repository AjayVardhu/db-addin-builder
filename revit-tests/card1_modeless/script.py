# -*- coding: utf-8 -*-
"""Card 1 test. Both buttons share this script; bundle.yaml configures the engine."""
import json

from pyrevit import DB, EXEC_PARAMS, UI, forms, revit, script


def configured_persistence():
    """Expected value in the generated bundle, not the resolved engine flag."""
    try:
        with open(script.get_bundle_file("bundle.yaml"), "r") as handle:
            values = [s.strip().split(":", 1)[1].strip()
                      for s in handle if s.strip().startswith("persistent:")]
    except (IOError, OSError, TypeError):
        return None
    if len(values) == 1 and values[0] in ("true", "false"):
        return values[0] == "true"
    return None


def resolved_persistence():
    """Read the executing command's engine config; never infer it from its YAML."""
    for get_cfg in (lambda: EXEC_PARAMS.script_runtime_cfgs.EngineConfigs,
                    lambda: EXEC_PARAMS.engine_cfgs):
        try:
            raw = get_cfg()
            for key in ("Persistent", "PersistentEngine", "persistent"):
                value = getattr(raw, key, None)
                if isinstance(value, bool):
                    return value
            parsed = json.loads(str(raw))
            value = parsed.get("persistent")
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
                self.window.status_tb.Text = set_comments(uiapp, self.window.origin, self.pending)
        except Exception:
            if not self.window.closed:
                self.window.status_tb.Text = "Could not finish Apply. Check Revit before retrying."
        finally:
            self.pending = None
            if not self.window.closed:
                self.window.apply_btn.IsEnabled = True

    def GetName(self):
        return "db. modeless test Apply"


def set_comments(uiapp, origin, value):
    uidoc = uiapp.ActiveUIDocument
    if uidoc is None or not origin.IsValidObject or not origin.Equals(uidoc.Document):
        return "The original model is not active. Nothing was changed."
    doc = uidoc.Document
    if doc.IsWorkshared:
        return "Use a disposable, non-workshared model for T4. Nothing was changed."
    # This test explicitly targets the selection when Revit starts Apply, not a saved preview.
    targets = []
    ids = list(uidoc.Selection.GetElementIds())
    for eid in ids:
        element = doc.GetElement(eid)
        param = element.get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS) if element else None
        if (param is not None and not param.IsReadOnly and param.StorageType == DB.StorageType.String
                and (param.AsString() or "") != value):
            targets.append(param)
    if not targets:
        return "No selected elements need an editable Comments change. Nothing was changed."
    t = DB.Transaction(doc, "Set Comments (modeless)")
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
    return "{}: {} changed, {} not changed.".format(doc.Title, changed, len(ids) - changed)


class EditorWindow(forms.WPFWindow):
    def __init__(self, xaml_file, origin, persistent):
        forms.WPFWindow.__init__(self, xaml_file)
        self.origin = origin
        self.closed = False
        self.handler = ApplyHandler(self)
        self.ex_event = UI.ExternalEvent.Create(self.handler)
        # Closing invalidates the queued edit before releasing the event.
        self.Closed += self.on_closed
        self.status_tb.Text = "Engine persistence = {}.".format(str(persistent).lower())

    def on_closed(self, sender, args):
        self.closed = True
        self.handler.pending = None
        self.ex_event.Dispose()

    def apply_click(self, sender, args):
        if self.closed or self.handler.pending is not None:
            return
        self.handler.pending = self.value_tb.Text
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
    expected = configured_persistence()
    actual = resolved_persistence()
    print("T4 expected persistence: {}; resolved: {}".format(expected, actual))
    if expected is None or expected != actual:
        forms.alert("T4 did not resolve the expected engine setting. Do not score this run.")
        return
    if revit.doc is None:
        forms.alert("Open a saved disposable model before running T4.")
        return
    EditorWindow("ui.xaml", revit.doc, actual).show()


main()
