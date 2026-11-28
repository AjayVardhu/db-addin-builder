# ---- file: MyTools.extension/MyTools.tab/Tools.panel/Set Mark.pushbutton/script.py ----
# -*- coding: utf-8 -*-
"""Opens a floating window that stays open. Type a value, select elements in Revit,
click Apply: the value is written to the Mark of the selected elements.
One undo step per Apply. Elements that cannot be edited are skipped and reported."""
# Built with db.Addin Builder (based on its pyRevit write starter + the modeless card).
#
# ASSUMPTIONS (nobody was available to ask):
# - Engine: IronPython 2.7, the pyRevit default. No f-strings, no type hints.
# - Revit 2021 to the newest release. Nothing here differs between those years
#   (no element id numbers are used), so lib/dbcompat.py is not needed by this button.
# - "Mark" means the built-in instance parameter (BuiltInParameter.ALL_MODEL_MARK),
#   so the tool also works in non-English Revit.
# - Scope is always the selection at the moment Apply is clicked. With nothing
#   selected the tool changes nothing and says so; it never falls back to the view.
# - An empty text box clears Mark, but only after a Yes/No confirmation.
# - More than CONFIRM_ABOVE elements asks for confirmation first.
# - The model may be workshared: elements owned by other users are skipped and listed.
# - The same Mark on several elements makes Revit raise its "duplicate Mark values"
#   warning. That is what was asked for, so the warning is collected and shown in the
#   window's result text. It still appears in Manage > Review Warnings.
#
# WHY IT IS BUILT THIS WAY: a window that stays open runs its button clicks outside
# Revit's API context. Writing to the model straight from apply_click crashes Revit or
# throws "Starting a transaction from an external application running outside of API
# context is not permitted". So the click only reads the text box and raises an
# ExternalEvent; Revit then calls the handler, and all API work happens there.
#
# NEEDS CHECKING in your installed pyRevit (I could not run this inside Revit):
# - forms.WPFWindow(xaml, literal_string=True): if your pyRevit is too old for it, save
#   the XAML below as ui.xaml beside this script and use forms.WPFWindow("ui.xaml").
# - script.get_envvar / script.set_envvar (used only to keep a single window open).
#   One-line check in the pyRevit console:  from pyrevit import script; print(script.get_envvar)
# - __persistentengine__ keeps the script engine alive for the open window.

from System.Collections.Generic import List

from pyrevit import revit, DB, UI, forms, script

from System.Windows import Visibility   # WPF is already loaded by pyrevit.forms

__persistentengine__ = True

TOOL_TITLE = "Set Mark"
TRANSACTION_NAME = "Set Mark on selected elements"   # the text shown in Revit's Undo list
CONFIRM_ABOVE = 500      # ask before changing more elements than this
PROGRESS_ABOVE = 200     # show progress with Cancel above this many elements
WINDOW_ENVVAR = "DB_SET_MARK_WINDOW"

logger = script.get_logger()

XAML = """
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="Set Mark" Width="360" SizeToContent="Height" MinWidth="300"
        ShowInTaskbar="False" WindowStartupLocation="CenterOwner" ResizeMode="CanResize"
        FocusManager.FocusedElement="{Binding ElementName=mark_tb}">
    <StackPanel Margin="12">
        <Label Content="_Mark value" Target="{Binding ElementName=mark_tb}" Padding="0,0,0,4"/>
        <TextBox x:Name="mark_tb" Padding="3"/>
        <TextBlock x:Name="status_tb" Margin="0,10,0,0" TextWrapping="Wrap"/>
        <StackPanel Orientation="Horizontal" HorizontalAlignment="Right" Margin="0,12,0,0">
            <Button x:Name="select_skipped_b" Content="_Select skipped" MinWidth="100"
                    Padding="8,3" Margin="0,0,8,0" Visibility="Collapsed"
                    Click="select_skipped_click"/>
            <Button x:Name="apply_b" Content="_Apply" MinWidth="76" Padding="8,3"
                    Margin="0,0,8,0" IsDefault="True" Click="apply_click"/>
            <Button x:Name="close_b" Content="_Close" MinWidth="76" Padding="8,3"
                    Click="close_click"/>
        </StackPanel>
    </StackPanel>
</Window>
"""


def doc_key(doc):
    """Identify a project without keeping the Document object between clicks."""
    return (doc.Title, doc.PathName)


def group_reasons(skipped):
    """[(id, reason)] -> 'Owned by Asha: 3; No Mark parameter: 2'."""
    counts = {}
    for _, reason in skipped:
        counts[reason] = counts.get(reason, 0) + 1
    return "; ".join("{}: {}".format(reason, counts[reason]) for reason in sorted(counts))


class WarningCollector(DB.IFailuresPreprocessor):
    """Collects Revit warnings raised by the write so they are reported, not lost."""

    def __init__(self):
        self.warnings = []

    def PreprocessFailures(self, accessor):
        for failure in accessor.GetFailureMessages():
            if failure.GetSeverity() == DB.FailureSeverity.Warning:
                self.warnings.append(failure.GetDescriptionText())
                accessor.DeleteWarning(failure)
            # Errors are left alone on purpose: Revit shows them and the user decides.
        return DB.FailureProcessingResult.Continue


class ApplyHandler(UI.IExternalEventHandler):
    """Revit calls Execute in a valid API context after ExternalEvent.Raise()."""

    def __init__(self):
        self.work = None      # function(uiapp), set by the window just before Raise()
        self.done = None      # function(), always called afterwards (re-enables Apply)
        self.failed = None    # function(), called when the work raised

    def Execute(self, uiapp):
        try:
            if self.work:
                self.work(uiapp)
        except Exception as ex:
            # Never show a raw exception to the user. Details go to the pyRevit log.
            logger.debug("Set Mark failed: {}".format(ex))
            if self.failed:
                self.failed()
        finally:
            self.work = None
            if self.done:
                self.done()

    def GetName(self):
        return "db. Set Mark apply handler"


class SetMarkWindow(forms.WPFWindow):
    def __init__(self, selected_count):
        forms.WPFWindow.__init__(self, XAML, literal_string=True)
        # The ExternalEvent must be created here, while the command is still running
        # (a valid API context), never later from a button click.
        self.handler = ApplyHandler()
        self.handler.done = self.work_finished
        self.handler.failed = self.work_failed
        self.ex_event = UI.ExternalEvent.Create(self.handler)
        # ElementIds only, never Element objects, between user actions.
        self.skipped_ids = []
        self.skipped_doc_key = None
        self.Closed += self.window_closed
        self.status_tb.Text = (
            "{} element(s) selected now. Apply writes to whatever is selected "
            "in Revit at the moment you click it.".format(selected_count))

    # ---- button clicks: NO Revit API calls in these three methods ----

    def apply_click(self, sender, args):
        mark = self.mark_tb.Text          # read the UI value now, use it later
        self.raise_work(lambda uiapp: self.apply_mark(uiapp, mark), "Applying...")

    def select_skipped_click(self, sender, args):
        self.raise_work(self.select_skipped, "Selecting skipped elements...")

    def close_click(self, sender, args):
        self.Close()

    def raise_work(self, work, busy_text):
        self.apply_b.IsEnabled = False    # Raise() returns at once; block double clicks
        self.select_skipped_b.IsEnabled = False
        self.status_tb.Text = busy_text
        self.handler.work = work
        if self.ex_event.Raise() != UI.ExternalEventRequest.Accepted:
            self.handler.work = None
            self.work_finished()
            self.status_tb.Text = ("Revit is busy and did not accept the request. "
                                   "Finish the current Revit command, then click Apply again.")

    # ---- called by the handler, on Revit's own thread (the window's thread too) ----

    def work_finished(self):
        self.apply_b.IsEnabled = True
        self.select_skipped_b.IsEnabled = True

    def work_failed(self):
        self.status_tb.Text = (
            "Could not apply. Nothing was changed by this click. Check that a project "
            "view is active and try again. For details, Ctrl+click the Set Mark button "
            "(pyRevit debug mode) and repeat.")

    def remember_skipped(self, doc, skipped):
        self.skipped_ids = [eid for eid, _ in skipped]
        self.skipped_doc_key = doc_key(doc) if skipped else None
        self.select_skipped_b.Visibility = Visibility.Visible if skipped \
            else Visibility.Collapsed

    def apply_mark(self, uiapp, mark):
        """All Revit API work for Apply. Runs inside the external event handler."""
        # Re-fetch the document every time: the user may have switched or closed projects.
        uidoc = uiapp.ActiveUIDocument
        if uidoc is None:
            self.status_tb.Text = "No project is open. Open a project, select elements, then click Apply."
            return
        doc = uidoc.Document
        if doc.IsReadOnly:
            self.status_tb.Text = "'{}' is read-only. Nothing was changed.".format(doc.Title)
            return

        ids = list(uidoc.Selection.GetElementIds())
        if not ids:
            self.remember_skipped(doc, [])
            self.status_tb.Text = "Nothing is selected. Select elements in Revit, then click Apply."
            return

        # Read and validate before the transaction starts.
        editable, skipped = [], []
        for eid in ids:
            el = doc.GetElement(eid)
            param = el.get_Parameter(DB.BuiltInParameter.ALL_MODEL_MARK) if el else None
            if param is None:
                skipped.append((eid, "No Mark parameter"))
            elif param.IsReadOnly:
                skipped.append((eid, "Mark is read-only"))
            elif doc.IsWorkshared and DB.WorksharingUtils.GetCheckoutStatus(
                    doc, eid) == DB.CheckoutStatus.OwnedByOtherUser:
                owner = DB.WorksharingUtils.GetWorksharingTooltipInfo(doc, eid).Owner
                skipped.append((eid, "Owned by {}".format(owner)))
            else:
                editable.append((eid, param))

        if not editable:
            self.remember_skipped(doc, skipped)
            self.status_tb.Text = "Nothing to change. {} element(s) selected, none can take a Mark. {}".format(
                len(ids), group_reasons(skipped))
            return

        # Friction only where it is earned: clearing values, or a large change.
        question = None
        if mark == "":
            question = "The text box is empty.\n\nClear Mark on {} element(s)?".format(len(editable))
        elif len(editable) > CONFIRM_ABOVE:
            question = "Change Mark to '{}' on {} element(s)?".format(mark, len(editable))
        if question:
            if skipped:
                question += "\n\n{} element(s) will be skipped: {}".format(
                    len(skipped), group_reasons(skipped))
            if not forms.alert(question, title=TOOL_TITLE, yes=True, no=True):
                self.status_tb.Text = "Cancelled. No elements were changed."
                return

        # One Apply = one transaction = one entry in the Undo list.
        # DB.Transaction is created directly (not revit.Transaction) because the
        # warning collector and roll back on Cancel need the transaction object.
        total = len(editable)
        changed = 0
        cancelled = False
        collector = WarningCollector()
        t = DB.Transaction(doc, TRANSACTION_NAME)
        t.Start()
        try:
            options = t.GetFailureHandlingOptions()
            options.SetFailuresPreprocessor(collector)
            t.SetFailureHandlingOptions(options)

            def write_one(eid, param):
                try:
                    if param.Set(mark):
                        return True
                    skipped.append((eid, "Revit refused the value"))
                except Exception:
                    # The ownership check is a snapshot; a single write can still fail.
                    skipped.append((eid, "Revit refused the value"))
                return False

            if total > PROGRESS_ABOVE:
                with forms.ProgressBar(title="Setting Mark ({value} of {max_value})",
                                       cancellable=True) as pb:
                    for i, (eid, param) in enumerate(editable):
                        if i % 25 == 0:
                            if pb.cancelled:
                                cancelled = True
                                break
                            pb.update_progress(i, total)
                        if write_one(eid, param):
                            changed += 1
            else:
                for eid, param in editable:
                    if write_one(eid, param):
                        changed += 1

            if cancelled:
                t.RollBack()
                self.remember_skipped(doc, [])
                self.status_tb.Text = "Cancelled. No elements were changed."
                return
            if t.Commit() != DB.TransactionStatus.Committed:
                self.remember_skipped(doc, [])
                self.status_tb.Text = "Revit rolled the change back. No elements were changed."
                return
        except Exception:
            if t.HasStarted() and not t.HasEnded():
                t.RollBack()
            raise
        finally:
            t.Dispose()

        # Result: changed, skipped with reasons, warnings grouped.
        self.remember_skipped(doc, skipped)
        if mark == "":
            lines = ["Mark cleared on {} element(s).".format(changed)]
        else:
            lines = ["Mark set to '{}' on {} element(s).".format(mark, changed)]
        if skipped:
            lines.append("Skipped {}: {}.".format(len(skipped), group_reasons(skipped)))
        if collector.warnings:
            lines.append("Revit warnings {}: {}.".format(
                len(collector.warnings),
                group_reasons([(None, text) for text in collector.warnings])))
        lines.append("One Ctrl+Z undoes this Apply.")
        self.status_tb.Text = "\n".join(lines)

    def select_skipped(self, uiapp):
        """Select the elements the last Apply skipped, so the user can deal with them."""
        uidoc = uiapp.ActiveUIDocument
        if uidoc is None or doc_key(uidoc.Document) != self.skipped_doc_key:
            self.status_tb.Text = ("The skipped elements belong to another project. "
                                   "Switch back to it and click Select skipped again.")
            return
        doc = uidoc.Document
        still_there = [eid for eid in self.skipped_ids if doc.GetElement(eid) is not None]
        uidoc.Selection.SetElementIds(List[DB.ElementId](still_there))
        self.status_tb.Text = "{} skipped element(s) are now selected.".format(len(still_there))

    def window_closed(self, sender, args):
        self.ex_event.Dispose()
        script.set_envvar(WINDOW_ENVVAR, None)


def bring_existing_forward():
    """Allow one window only. True when an open one was brought to the front."""
    try:
        existing = script.get_envvar(WINDOW_ENVVAR)
        if existing is not None and existing.IsLoaded:
            existing.Activate()
            return True
    except Exception:
        pass      # a stale reference from an earlier session: open a new window
    return False


if not bring_existing_forward():
    # This runs while the command is executing, which is a valid API context.
    window = SetMarkWindow(len(revit.get_selection().element_ids))
    script.set_envvar(WINDOW_ENVVAR, window)
    window.show()      # .show() is modeless: the window stays open while you work in Revit

# VERIFIED: read against the db.Addin Builder cards and passed its safety check script.
# NOT run inside Revit. The modeless pyRevit pattern itself is marked "Untested" in the
# skill, so do this 3-minute check in your Revit year before relying on it:
#   1. Click Set Mark, select a wall, type A1, click Apply. Mark changes, Revit stays
#      responsive, the window stays open. Undo list shows one "Set Mark on selected
#      elements" entry; one Ctrl+Z restores the old Mark.
#   2. Select 10 elements, Apply: still one Undo entry; the result mentions Revit's
#      duplicate Mark warning.
#   3. With the window open, switch to another open project and click Apply (it acts on
#      the active project), then close all projects and click Apply (a message, no crash).
#   4. Click the ribbon button again: the same window comes forward, no second window.


# ---- file: MyTools.extension/MyTools.tab/Tools.panel/Set Mark.pushbutton/bundle.yaml ----
# (YAML, shown as comments so this single answer file stays valid Python.
#  Remove the leading "# " from each line when saving it as bundle.yaml.)
#
# title: "Set\nMark"
# tooltip: "Opens a window that stays open. Select elements, type a value, click Apply to write it to their Mark. One undo step per Apply. Reports what was skipped."
# author: ""
# min_revit_version: 2021
#
# Also place icon.png and icon.dark.png (the dark-theme icon for Revit 2024 and later)
# in the same folder. The skill's starter script creates both:
#   python scripts/db_new_pyrevit.py --out <folder> --button "Set Mark" --kind write
