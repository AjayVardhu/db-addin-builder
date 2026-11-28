# -*- coding: utf-8 -*-
"""Card 1 test: a window that stays open while you work in Revit. Apply sets Comments on the selection."""
# Revit test button for card 1 (threading). Follows references/threading.md, pyRevit pattern.
# Engine: IronPython 2.7. The only difference between test buttons A and B is the line below.
#__ENGINE_LINE__

from pyrevit import forms, revit, DB, UI

PARAM_NAME = "Comments"


class ApplyHandler(UI.IExternalEventHandler):
    def __init__(self):
        self.work = None

    def Execute(self, uiapp):
        try:
            if self.work:
                self.work(uiapp)
        except Exception as ex:
            forms.alert(str(ex))
        finally:
            self.work = None

    def GetName(self):
        return "db. apply handler"


class EditorWindow(forms.WPFWindow):
    def __init__(self, xaml_file):
        forms.WPFWindow.__init__(self, xaml_file)
        self.handler = ApplyHandler()
        self.ex_event = UI.ExternalEvent.Create(self.handler)

    def apply_click(self, sender, args):
        value = self.value_tb.Text
        window = self

        def work(uiapp):
            uidoc = uiapp.ActiveUIDocument
            if uidoc is None:
                window.status_tb.Text = "No project is open. Nothing was changed."
                return
            doc = uidoc.Document
            ids = list(uidoc.Selection.GetElementIds())
            if not ids:
                window.status_tb.Text = "Nothing is selected in {}. Nothing was changed.".format(doc.Title)
                return
            changed, skipped = 0, 0
            t = DB.Transaction(doc, "Set Comments (modeless)")   # own transaction: see card 2
            t.Start()
            try:
                for eid in ids:
                    param = doc.GetElement(eid).LookupParameter(PARAM_NAME)
                    if param is None or param.IsReadOnly or param.StorageType != DB.StorageType.String:
                        skipped += 1
                    elif param.Set(value):
                        changed += 1
                    else:
                        skipped += 1
                kept = t.Commit() == DB.TransactionStatus.Committed
            except Exception:
                if t.HasStarted() and not t.HasEnded():
                    t.RollBack()
                raise
            if not kept:
                window.status_tb.Text = "Revit did not keep the change. Nothing was changed."
                return
            window.status_tb.Text = "{}: set '{}' on {}, skipped {}.".format(doc.Title, value, changed, skipped)

        self.handler.work = work
        self.ex_event.Raise()
        self.status_tb.Text = "Sent to Revit..."


EditorWindow("ui.xaml").show()   # .show() is modeless, .show_dialog() is modal
