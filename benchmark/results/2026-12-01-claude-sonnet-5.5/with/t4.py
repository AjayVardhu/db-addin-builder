# -*- coding: utf-8 -*-
"""Add a prefix to the Mark of every selected door."""
# Engine: IronPython 2.7 (pyRevit default). Single-file button: put this as script.py in a
# *.pushbutton folder (add icon.png / bundle.yaml as usual).
# Assumptions (no one to ask):
#  - Scope is the current selection only. Nothing selected (or no doors selected) -> message, no change.
#  - A prefix is added even if the Mark already starts with it? No: such doors are skipped, so
#    running the button twice does not double the prefix.
#  - Doors owned by another user in a workshared model are skipped and reported.
#  - The window is modal, so it needs no external event; the model is written after it closes.

from pyrevit import revit, DB, forms, script

TOOL_TITLE = "Prefix Door Marks"

doc = revit.doc
uidoc = revit.uidoc
output = script.get_output()

XAML = """
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="Prefix Door Marks" Width="440" MinWidth="360" Height="380" MinHeight="300"
        ResizeMode="CanResizeWithGrip" ShowInTaskbar="False"
        WindowStartupLocation="CenterScreen">
    <Grid Margin="12">
        <Grid.RowDefinitions>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="*"/>
            <RowDefinition Height="Auto"/>
        </Grid.RowDefinitions>
        <TextBlock x:Name="scope_tb" Grid.Row="0" TextWrapping="Wrap" FontWeight="SemiBold" Margin="0,0,0,10"/>
        <Grid Grid.Row="1" Margin="0,0,0,10">
            <Grid.ColumnDefinitions>
                <ColumnDefinition Width="Auto"/>
                <ColumnDefinition Width="*"/>
            </Grid.ColumnDefinitions>
            <Label x:Name="prefix_label" Grid.Column="0" Content="_Prefix:" Padding="0,0,8,0"
                   VerticalAlignment="Center" Target="{Binding ElementName=prefix_tb}"/>
            <TextBox x:Name="prefix_tb" Grid.Column="1" Padding="2" VerticalContentAlignment="Center"/>
        </Grid>
        <TextBlock x:Name="summary_tb" Grid.Row="2" TextWrapping="Wrap" Margin="0,0,0,6"/>
        <ListBox x:Name="preview_lb" Grid.Row="3" Margin="0,0,0,12"
                 ScrollViewer.HorizontalScrollBarVisibility="Auto"/>
        <StackPanel Grid.Row="4" Orientation="Horizontal" HorizontalAlignment="Right">
            <Button x:Name="ok_btn" Content="OK" IsDefault="True" MinWidth="80" Padding="12,4" Margin="0,0,8,0"/>
            <Button x:Name="cancel_btn" Content="Cancel" IsCancel="True" MinWidth="80" Padding="12,4"/>
        </StackPanel>
    </Grid>
</Window>
"""

PREVIEW_ROWS = 200


def worksharing_reason(el):
    """Why a workshared element cannot be edited now, or None."""
    if not doc.IsWorkshared:
        return None
    if DB.WorksharingUtils.GetCheckoutStatus(doc, el.Id) == DB.CheckoutStatus.OwnedByOtherUser:
        return "Owned by another user"
    updates = DB.WorksharingUtils.GetModelUpdatesStatus(doc, el.Id)
    if updates in (DB.ModelUpdatesStatus.UpdatedInCentral, DB.ModelUpdatesStatus.DeletedInCentral):
        return "Changed in central - Reload Latest first"
    return None


def selected_doors():
    """Doors among the selected elements (by BuiltInCategory, so any Revit language works)."""
    doors = []
    for eid in uidoc.Selection.GetElementIds():
        el = doc.GetElement(eid)
        if el is None or el.Category is None:
            continue
        # IntegerValue works through Revit 2024; .Value is the 2024+ name. Compare both safely.
        cat_id = el.Category.Id
        try:
            cat_val = cat_id.Value
        except AttributeError:
            cat_val = cat_id.IntegerValue
        if cat_val == int(DB.BuiltInCategory.OST_Doors):
            doors.append(el)
    return doors


def read_rows(doors):
    """(door, mark parameter, current mark, reason it can never be written or None)."""
    rows = []
    for el in doors:
        p = el.get_Parameter(DB.BuiltInParameter.ALL_MODEL_MARK)
        if p is None:
            rows.append((el, None, "", "No Mark parameter"))
        elif p.IsReadOnly:
            rows.append((el, p, "", "Mark is read-only"))
        else:
            rows.append((el, p, p.AsString() or "", worksharing_reason(el)))
    return rows


def plan(rows, prefix):
    """Split rows into (to write, skipped with reason) for this prefix."""
    editable, skipped = [], []
    for el, p, current, reason in rows:
        if reason:
            skipped.append((el, reason))
        elif prefix and current.startswith(prefix):
            skipped.append((el, "Mark already starts with the prefix"))
        else:
            editable.append((el, p, current))
    return editable, skipped


def group_reasons(skipped):
    counts = {}
    for _el, reason in skipped:
        counts[reason] = counts.get(reason, 0) + 1
    return sorted(counts.items(), key=lambda kv: -kv[1])


class PrefixWindow(forms.WPFWindow):
    def __init__(self, rows):
        forms.WPFWindow.__init__(self, XAML, literal_string=True)
        self.rows = rows
        self.accepted = False
        self.prefix = ""
        self.scope_tb.Text = "Add a prefix to the Mark of {} selected door(s).".format(len(rows))
        self.prefix_tb.TextChanged += self.prefix_changed
        self.ok_btn.Click += self.ok_click
        self.refresh()
        self.prefix_tb.Focus()

    def prefix_changed(self, sender, args):
        self.refresh()

    def refresh(self):
        prefix = self.prefix_tb.Text
        editable, skipped = plan(self.rows, prefix)
        summary = "Will change: {}.  Will skip: {}.".format(len(editable), len(skipped))
        for reason, count in group_reasons(skipped)[:3]:
            summary += "\n  {} - {}".format(count, reason)
        self.summary_tb.Text = summary
        lines = ["{} [{}]:  '{}'  ->  '{}{}'".format(el.Name, el.Id.ToString(), current, prefix, current)
                 for el, _p, current in editable[:PREVIEW_ROWS]]
        if len(editable) > PREVIEW_ROWS:
            lines.append("... and {} more".format(len(editable) - PREVIEW_ROWS))
        self.preview_lb.ItemsSource = lines
        # An empty prefix would change nothing, so OK stays off until something is typed.
        self.ok_btn.IsEnabled = bool(prefix) and bool(editable)

    def ok_click(self, sender, args):
        self.prefix = self.prefix_tb.Text
        self.accepted = True
        self.Close()


doors = selected_doors()
if not doors:
    forms.alert("Select one or more doors in Revit first, then click the button again.",
                title=TOOL_TITLE, exitscript=True)

rows = read_rows(doors)
window = PrefixWindow(rows)
window.show_dialog()
if not window.accepted:
    script.exit()          # Cancel, Esc or X: nothing changed

prefix = window.prefix
editable, skipped = plan(rows, prefix)

# One transaction = one undo step. Count a change only after Commit returned Committed.
changed, refused = [], []
t = DB.Transaction(doc, "Prefix door marks")
t.Start()
try:
    for el, p, current in editable:
        if p.Set(prefix + current):
            changed.append(el)
        else:
            refused.append((el, "Revit refused the value"))
    kept = t.Commit() == DB.TransactionStatus.Committed
except Exception:
    if t.HasStarted() and not t.HasEnded():
        t.RollBack()
    forms.alert("Nothing was changed. The change stopped before it finished. "
                "Check the selected doors and run again.", title=TOOL_TITLE, exitscript=True)

output.print_md("## {}".format(TOOL_TITLE))
if not kept:
    output.print_md("**Nothing was changed.** Revit did not keep the change.")
    script.exit()

skipped.extend(refused)
output.print_md("**Changed:** {}  |  **Skipped:** {}".format(len(changed), len(skipped)))
for reason, count in group_reasons(skipped):
    output.print_md("- {} skipped: {}".format(count, reason))
if skipped:
    output.print_table(
        table_data=[[output.linkify(el.Id), reason] for el, reason in skipped],
        columns=["Element", "Why skipped"],
        title="Skipped doors")
if changed:
    output.print_md("One Ctrl+Z undoes this whole change.")
# Check in Revit: select 3 doors with Marks, click the button, type "A-", OK; Marks read "A-<old>";
# Ctrl+Z restores them in one step.
