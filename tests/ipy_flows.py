# -*- coding: utf-8 -*-
# db-check: skip-file -- a test, not a Revit tool
"""Uses the starters' windows as a person would: real WPF and IronPython 2.7.12, invented model data.

  ipy.exe tests/ipy_flows.py <folder for the pictures>

pyRevit's WPFWindow is replaced by a small class that loads the XAML the same way pyRevit does
(wpf.LoadComponent on the subclass), and Revit's elements by plain objects. It clicks buttons, types
and presses Space, and checks what the script then does. It proves the windows and the scripts' logic,
not Revit's behaviour.
"""
import os
import sys
import tempfile
import traceback

import clr
for name in ("PresentationFramework", "PresentationCore", "WindowsBase", "System.Xaml"):
    clr.AddReference(name)
import wpf
from System import Action
from System.IO import FileMode, FileStream
from System.Threading import ApartmentState, Thread, ThreadStart
from System.Windows import RoutedEventArgs, Window, WindowStartupLocation
from System.Windows.Controls import CheckBox
from System.Windows.Controls.Primitives import ButtonBase
from System.Windows.Input import Key, Keyboard, KeyEventArgs
from System.Windows.Media import PixelFormats, VisualTreeHelper
from System.Windows.Media.Imaging import BitmapFrame, PngBitmapEncoder, RenderTargetBitmap
from System.Windows.Threading import DispatcherPriority

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "..", "skills", "db-addin-builder", "assets", "pyrevit")
sys.path.insert(0, ASSETS)
OUT = os.path.abspath(sys.argv[1])
if not os.path.isdir(OUT):
    os.makedirs(OUT)

failures = []
person = [None]                 # what the person does while a dialog is open


class Bag(object):
    def __init__(self, **values):
        self.__dict__.update(values)


def check(condition, message):
    if not condition:
        failures.append(message)


def settle(window):
    window.UpdateLayout()
    window.Dispatcher.Invoke(DispatcherPriority.ApplicationIdle, Action(lambda: None))


class WPFWindow(Window):
    """Loads the XAML like pyRevit's class of the same name; show_dialog runs the person, then returns."""

    def __init__(self, xaml_file):
        path = xaml_file if os.path.isabs(xaml_file) else os.path.join(ASSETS, "window.xaml")
        wpf.LoadComponent(self, path)

    def show_dialog(self):
        self.ShowActivated = False
        self.WindowStartupLocation = WindowStartupLocation.Manual
        self.Show()
        settle(self)
        try:
            person[0](self)
        finally:
            self.Close()


def click(button):
    check(button.IsEnabled, "clicked a button that is off: %s" % button.Content)
    button.RaiseEvent(RoutedEventArgs(ButtonBase.ClickEvent))


def inside(element, kind):
    for i in range(VisualTreeHelper.GetChildrenCount(element)):
        child = VisualTreeHelper.GetChild(element, i)
        if isinstance(child, kind):
            yield child
        for found in inside(child, kind):
            yield found


def picture(window, name):
    settle(window)
    root = VisualTreeHelper.GetChild(window, 0)
    bitmap = RenderTargetBitmap(int(root.ActualWidth * 2), int(root.ActualHeight * 2), 192, 192, PixelFormats.Pbgra32)
    bitmap.Render(root)
    encoder = PngBitmapEncoder()
    encoder.Frames.Add(BitmapFrame.Create(bitmap))
    stream = FileStream(os.path.join(OUT, name + ".png"), FileMode.Create)
    encoder.Save(stream)
    stream.Close()


# ---- invented pyRevit and Revit ---------------------------------------------------------------------
class Transaction(object):
    log = []

    def __init__(self, doc, name):
        self.name = name

    def Start(self):
        pass

    def Commit(self):
        Transaction.log.append(self.name)
        return "Committed"

    def HasStarted(self):
        return True

    def HasEnded(self):
        return True


class Param(object):
    IsReadOnly, StorageType = False, "String"

    def __init__(self, value):
        self.value = value

    def AsString(self):
        return self.value

    def Set(self, value):
        self.value = value
        return True


class Module(type(sys)):
    pass


class Left(Exception):
    pass


def leave():
    raise Left()


printed = []
pyrevit = Module("pyrevit")
pyrevit.forms = Bag(WPFWindow=WPFWindow, alert=lambda *a, **k: printed.append(("alert", a)))
pyrevit.revit = Bag(doc=Bag(IsWorkshared=False))
pyrevit.DB = Bag(BuiltInParameter=Bag(ALL_MODEL_INSTANCE_COMMENTS="C"), StorageType=Bag(String="String"),
                 Transaction=Transaction, TransactionStatus=Bag(Committed="Committed"))
pyrevit.script = Bag(exit=leave, get_output=lambda: Bag(
    print_md=printed.append, print_table=lambda **k: None, linkify=lambda i: i))
sys.modules["pyrevit"] = pyrevit
compat = Module("dbcompat")
compat.find_param = lambda element, key: element.param
compat.id_value = lambda number: number
compat.environment_note = lambda: ""
sys.modules["dbcompat"] = compat

import dbpick
import dbtheme
import dbui


def run_dialog(values, what_the_person_does):
    """window_script.py from start to end."""
    elements = [Bag(Id=100 + i, Name="Door", param=Param(v)) for i, v in enumerate(values)]
    dbui.choose_scope = lambda title: (elements, "selection")
    person[0] = what_the_person_does
    path = os.path.join(ASSETS, "window_script.py")
    try:
        with open(path) as handle:
            exec(compile(handle.read(), path, "exec"), {"__name__": "__main__"})
    except Left:
        pass
    return [element.param.value for element in elements]


def dialog_flow():
    def type_and_go(window):
        check(window.ok_btn.Content == "Set on 2 elements", "dialog: button says %r" % window.ok_btn.Content)
        window.value_tb.Text = "60 min"
        settle(window)
        check(window.ok_btn.Content == "Set on 3 elements", "dialog: the button did not follow the typing")
        check(window.preview_lb.Items.Count == 3, "dialog: the preview did not follow the typing")
        click(window.ok_btn)

    check(run_dialog(["", "CHECKED", "old"], type_and_go) == ["60 min"] * 3, "dialog: values not written")
    check(Transaction.log == ["Set Comments on elements"], "dialog: not one transaction: %r" % Transaction.log)
    del Transaction.log[:]
    check(run_dialog(["a", "b"], lambda window: click(window.cancel_btn)) == ["a", "b"], "dialog: Cancel wrote something")
    check(Transaction.log == [], "dialog: Cancel opened a transaction")


def some_views():
    rows = [dbpick.Row("Level %d - Floor Plan" % (i + 1), value=i, detail="1:100") for i in range(30)]
    rows[1] = dbpick.Row("Level 2 - Floor Plan", value=1, note="Already on A-102")
    rows += [dbpick.Row("Section %s" % letter, value=letter, detail="1:50") for letter in "ABCDE"]
    return rows


def pick(what_the_person_does, rows=None):
    person[0] = what_the_person_does
    return dbpick.choose("Which views go on sheet A-101?", rows or some_views(), verb="Place", noun="view")


def pick_flow():
    def search_and_tick(window):
        check(not window.ok_btn.IsEnabled and window.ok_btn.Content == "Place", "pick: the button starts on")
        window.search_tb.Text = "SECTION 1:50"
        settle(window)
        check(window.rows_lb.Items.Count == 5, "pick: search shows %d rows" % window.rows_lb.Items.Count)
        click(window.all_btn)
        check(window.ok_btn.Content == "Place 5 views", "pick: button says %r" % window.ok_btn.Content)
        window.search_tb.Text = "level"
        settle(window)
        check("5 not shown" in window.status_tb.Text, "pick: hidden ticks are not reported: %s" % window.status_tb.Text)
        boxes = list(inside(window.rows_lb, CheckBox))
        check(boxes and not boxes[1].IsEnabled, "pick: a view on another sheet can be ticked")
        boxes[0].IsChecked = True                       # a click changes the box, then raises Click
        boxes[0].RaiseEvent(RoutedEventArgs(ButtonBase.ClickEvent))
        settle(window)
        check(window.ok_btn.Content == "Place 6 views", "pick: a ticked box did not count: %r" % window.ok_btn.Content)
        click(window.ok_btn)

    check(pick(search_and_tick) == [0, "A", "B", "C", "D", "E"], "pick: wrong rows returned")

    def space(window):
        for row in list(window.rows_lb.Items)[:3]:
            window.rows_lb.SelectedItems.Add(row)
        source = __import__("System.Windows", fromlist=["PresentationSource"]).PresentationSource.FromVisual(window)
        event = KeyEventArgs(Keyboard.PrimaryDevice, source, 0, Key.Space)
        event.RoutedEvent = Keyboard.PreviewKeyDownEvent
        window.rows_lb.RaiseEvent(event)
        settle(window)
        check(len(window.rows_lb.SelectedItems) == 3, "pick: Space lost the selection")
        click(window.ok_btn)

    check(pick(space) == [0, 2], "pick: Space did not tick the selected rows that can be ticked")
    check(pick(lambda window: click(window.all_btn)) is None, "pick: closing the window returned a choice")

    def nothing(window):
        window.search_tb.Text = "basement"
        settle(window)
        check(window.rows_lb.Items.Count == 0 and not window.ok_btn.IsEnabled, "pick: an empty search leaves the button on")

    check(pick(nothing) is None, "pick: an empty search returned a choice")


def pictures():
    real = dbtheme.is_dark
    for dark, theme in ((False, "light"), (True, "dark")):
        dbtheme.is_dark = lambda dark=dark: dark
        rows = some_views()
        for i in (0, 2, 3):
            rows[i].ticked = True
        pick(lambda window: picture(window, "picklist-" + theme), rows)
    dbtheme.is_dark = real


def run():
    os.environ["APPDATA"] = tempfile.mkdtemp()
    for flow in (dialog_flow, pick_flow, pictures):
        try:
            flow()
        except Exception:
            failures.append("%s\n%s" % (flow.__name__, traceback.format_exc()))


thread = Thread(ThreadStart(run))
thread.SetApartmentState(ApartmentState.STA)
thread.Start()
thread.Join()
for line in failures:
    print("FAILED: " + line)
if failures:
    sys.exit(1)
print("all flows passed")
