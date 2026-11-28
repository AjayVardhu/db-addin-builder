# file: MyTools.extension/MyTools.tab/Edit.panel/SetMark.pushbutton/script.py
# -*- coding: utf-8 -*-
"""Floating (modeless) window that writes the text box value into the Mark
parameter of the currently selected elements each time Apply is clicked.

Assumptions (nobody was available to ask):
- Runs under pyRevit's default IronPython engine (not CPython); the modeless
  window and the IExternalEventHandler subclass both rely on it.
- "Selected elements" means whatever is selected in the active document at
  the moment Apply is clicked, so you can change the selection (or switch
  document) while the window stays open.
- An empty text box is allowed and clears the Mark of the selection.
- Elements without a writable Mark (no Mark parameter, or read-only) are
  skipped and counted in the status line rather than stopping the run.
- Giving several elements the same Mark makes Revit raise its normal
  "duplicate Mark values" warning. That is left visible on purpose.
- All changes go into one transaction, so one Ctrl+Z undoes one Apply.
"""

__title__ = "Set\nMark"
__doc__ = "Keeps a small window open. Apply writes the text into the Mark " \
          "of the selected elements."
__author__ = "AV"

# Keeps the script engine alive after the script finishes. Without this the
# modeless window's event handlers stop working once the script returns.
__persistentengine__ = True

from pyrevit import forms
from pyrevit import DB, UI

XAML = """
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="Set Mark"
        Width="320" SizeToContent="Height"
        ResizeMode="NoResize" ShowInTaskbar="False"
        WindowStartupLocation="CenterOwner">
    <StackPanel Margin="12">
        <TextBlock Text="Mark value" Margin="0,0,0,4"/>
        <TextBox x:Name="mark_tb" Height="24"
                 VerticalContentAlignment="Center"
                 KeyDown="mark_tb_keydown"/>
        <StackPanel Orientation="Horizontal" HorizontalAlignment="Right"
                    Margin="0,10,0,0">
            <Button x:Name="apply_btn" Content="Apply" Width="80" Height="26"
                    Click="apply_click"/>
            <Button Content="Close" Width="80" Height="26" Margin="8,0,0,0"
                    Click="close_click"/>
        </StackPanel>
        <TextBlock x:Name="status_tb" Margin="0,10,0,0" TextWrapping="Wrap"
                   Foreground="Gray" Text="Select elements, then click Apply."/>
    </StackPanel>
</Window>
"""


class SetMarkHandler(UI.IExternalEventHandler):
    """Does the actual model change.

    A modeless window must not touch the Revit document directly: Revit only
    allows transactions inside a valid API context. Apply therefore raises an
    ExternalEvent and Revit calls Execute() here when it is ready.
    """

    def __init__(self):
        self.value = ""
        self.report = None  # callable(str), set by the window

    def _say(self, message):
        if self.report:
            try:
                self.report(message)
            except Exception:
                pass  # window may already be closed

    def Execute(self, uiapp):
        # Nothing may escape from here: an unhandled exception inside an
        # external event handler surfaces as a Revit error dialog.
        try:
            uidoc = uiapp.ActiveUIDocument
            if uidoc is None:
                self._say("No document is open.")
                return
            doc = uidoc.Document
            if doc.IsReadOnly:
                self._say("The active document is read-only.")
                return

            element_ids = list(uidoc.Selection.GetElementIds())
            if not element_ids:
                self._say("Nothing is selected.")
                return

            done = 0
            skipped = 0
            t = DB.Transaction(doc, "Set Mark")
            t.Start()
            try:
                for element_id in element_ids:
                    element = doc.GetElement(element_id)
                    param = None
                    if element is not None:
                        param = element.get_Parameter(
                            DB.BuiltInParameter.ALL_MODEL_MARK)
                    if param is None or param.IsReadOnly:
                        skipped += 1
                        continue
                    try:
                        param.Set(self.value)
                        done += 1
                    except Exception:
                        skipped += 1
                if done:
                    status = t.Commit()
                    if status != DB.TransactionStatus.Committed:
                        self._say("Revit did not commit the change "
                                  "({}).".format(status))
                        return
                else:
                    t.RollBack()
            except Exception:
                if t.HasStarted() and not t.HasEnded():
                    t.RollBack()
                raise

            if self.value:
                message = 'Mark "{}" written to {} element(s).'.format(
                    self.value, done)
            else:
                message = "Mark cleared on {} element(s).".format(done)
            if skipped:
                message += " {} skipped (no editable Mark).".format(skipped)
            self._say(message)
        except Exception as err:
            self._say("Failed: {}".format(err))

    def GetName(self):
        return "Set Mark on selected elements"


class SetMarkWindow(forms.WPFWindow):
    def __init__(self, handler, external_event):
        # literal_string=True lets the XAML live in this file.
        forms.WPFWindow.__init__(self, XAML, literal_string=True)
        self._handler = handler
        self._event = external_event
        self._handler.report = self.set_status
        self.Closed += self._on_closed
        self.mark_tb.Focus()

    def set_status(self, message):
        self.status_tb.Text = message

    def apply_click(self, sender, args):
        # Read the text now, so later edits cannot change a pending request.
        self._handler.value = self.mark_tb.Text or ""
        result = self._event.Raise()
        if result == UI.ExternalEventRequest.Accepted:
            self.set_status("Working...")
        elif result == UI.ExternalEventRequest.Pending:
            self.set_status("Previous Apply is still waiting for Revit.")
        else:
            self.set_status("Revit is busy. Finish the current command "
                            "and click Apply again.")

    def mark_tb_keydown(self, sender, args):
        # Enter in the text box behaves like Apply.
        if str(args.Key) in ("Return", "Enter"):
            self.apply_click(sender, args)
            args.Handled = True

    def close_click(self, sender, args):
        self.Close()

    def _on_closed(self, sender, args):
        self._handler.report = None
        try:
            self._event.Dispose()
        except Exception:
            pass


# The ExternalEvent has to be created here, while the pyRevit command is
# running (a valid API context); it cannot be created later from a button
# click in the modeless window.
handler = SetMarkHandler()
external_event = UI.ExternalEvent.Create(handler)

# show() (not show_dialog()) opens the window modeless, so Revit stays usable
# and the window stays open until the user closes it. pyRevit sets the Revit
# main window as owner, which keeps it floating above Revit.
window = SetMarkWindow(handler, external_event)
window.show()
