# -*- coding: utf-8 -*-
"""pyRevit button script (put as script.py in a .pushbutton folder).

Assumptions:
- IronPython 2.7 engine under pyRevit.
- "Selected doors" = currently selected elements in the active view whose
  category is OST_Doors. Non-door elements are ignored.
- Mark = ALL_MODEL_MARK built-in parameter (instance "Mark").
- Doors with a read-only Mark parameter are skipped and reported.
"""
from pyrevit import revit, DB, forms, script

doc = revit.doc
uidoc = revit.uidoc

XAML = """
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="Add Mark Prefix" Height="150" Width="300"
        WindowStartupLocation="CenterScreen" ResizeMode="NoResize"
        ShowInTaskbar="False" Topmost="True">
    <StackPanel Margin="12">
        <TextBlock Text="Prefix to add to door Marks:" Margin="0,0,0,6"/>
        <TextBox x:Name="prefix_tb" Height="24" Margin="0,0,0,10"/>
        <StackPanel Orientation="Horizontal" HorizontalAlignment="Right">
            <Button x:Name="ok_btn" Content="OK" Width="70" Margin="0,0,6,0"
                    IsDefault="True" Click="ok_click"/>
            <Button x:Name="cancel_btn" Content="Cancel" Width="70"
                    IsCancel="True" Click="cancel_click"/>
        </StackPanel>
    </StackPanel>
</Window>
"""


class PrefixWindow(forms.WPFWindow):
    def __init__(self):
        # Assumption: WPFWindow accepts XAML string when literal_string=True
        forms.WPFWindow.__init__(self, XAML, literal_string=True)
        self.prefix = None
        self.prefix_tb.Focus()

    def ok_click(self, sender, args):
        self.prefix = self.prefix_tb.Text
        self.Close()

    def cancel_click(self, sender, args):
        self.prefix = None
        self.Close()


def get_selected_doors():
    doors = []
    for eid in uidoc.Selection.GetElementIds():
        el = doc.GetElement(eid)
        if el is None or el.Category is None:
            continue
        if el.Category.Id.IntegerValue == int(DB.BuiltInCategory.OST_Doors):
            doors.append(el)
    return doors


doors = get_selected_doors()
if not doors:
    forms.alert("Select one or more doors first.", exitscript=True)

win = PrefixWindow()
win.ShowDialog()

if not win.prefix:
    script.exit()

prefix = win.prefix
changed = 0
skipped = []

with revit.Transaction("Add prefix to door Marks"):
    for door in doors:
        p = door.get_Parameter(DB.BuiltInParameter.ALL_MODEL_MARK)
        if p is None or p.IsReadOnly:
            skipped.append(door.Id.IntegerValue)
            continue
        current = p.AsString() or ""
        p.Set(prefix + current)
        changed += 1

msg = "Updated {} door(s).".format(changed)
if skipped:
    msg += "\nSkipped (read-only Mark): {}".format(
        ", ".join(str(i) for i in skipped))
forms.alert(msg)
