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
    """Loads the XAML like pyRevit's class of the same name; show_dialog runs the person, then returns.
    With no person the window is really modal, as in Revit: the progress window closes itself."""
    last = None

    def __init__(self, xaml_file):
        WPFWindow.last = self
        path = xaml_file if os.path.isabs(xaml_file) else os.path.join(ASSETS, "window.xaml")
        wpf.LoadComponent(self, path)

    def show_dialog(self):
        self.ShowActivated = False
        self.WindowStartupLocation = WindowStartupLocation.Manual
        if person[0] is None:
            self.ShowDialog()
            return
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
compat.name_of = lambda element: element.Name
compat.environment_note = lambda: ""
sys.modules["dbcompat"] = compat

import dbjob
import dbpick
import dbprogress
import dbresult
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


def progress_flow():
    person[0] = None
    WPFWindow.last = None
    seen = []
    check(dbprogress.run("Updating doors", range(5), seen.append, noun="door") is True, "progress: a short job failed")
    check(seen == [0, 1, 2, 3, 4] and WPFWindow.last is None, "progress: a short job opened a window")

    dbprogress.WAIT = 0                                 # from here on the window opens at once
    dbprogress.REPAINT = 0

    def job(at, act):
        """Runs 40 items; act happens during one of them. Returns what run() said and the items done."""
        done = []

        def work(item):
            if item == at:
                act(WPFWindow.last)
            done.append(item)
        return dbprogress.run("Updating doors", range(40), work, noun="door"), done

    def look(window):
        check(window.IsVisible, "progress: the window is not open during the work")
        check(window.count_tb.Text == "20 of 40 doors" and window.bar.Value == 20,
              "progress: shows %r at item 20" % window.count_tb.Text)

    check(job(20, look) == (True, list(range(40))), "progress: a full run did not do every item")
    check(not WPFWindow.last.IsVisible, "progress: the window stayed open")
    for name, act in (("Cancel", lambda window: click(window.cancel_btn)), ("the X", lambda window: window.Close())):
        finished, done = job(20, act)
        check(finished is False, "progress: %s did not cancel" % name)
        check(done == list(range(21)), "progress: %s did not stop after the current item: %d" % (name, len(done)))
        check(WPFWindow.last.cancel_btn.Content == "Stopping...", "progress: %s is not acknowledged" % name)
        check(not WPFWindow.last.IsVisible, "progress: the window stayed open after " + name)

    def fail(window):
        raise ValueError("no such type")

    try:
        job(20, fail)
        failures.append("progress: an error in the work was swallowed")
    except ValueError:
        check(not WPFWindow.last.IsVisible, "progress: the window stayed open after an error")
    check(dbprogress.progress_text(412, 5000, "door") == "412 of 5,000 doors", "progress: the count is written wrong")


def skipped_doors():
    rows = [dbresult.Row("M_Single-Flush [%d]" % (348211 + i), "Already '60 min'", value=i) for i in range(4)]
    rows[2:2] = [dbresult.Row(u"T\u00fcr 0,90 [%d]" % (351000 + i), "Owned by another user", value=100 + i) for i in range(9)]
    return rows + [dbresult.Row("M_Door-Curtain-Wall [352118]", "No 'Fire Rating' parameter")]


def result(what_the_person_does, rows):
    person[0] = what_the_person_does
    return dbresult.show("Set Fire Rating", dbresult.headline(39, len(rows), "door"), rows, noun="door",
                         note="One Ctrl+Z undoes this whole change.")


def result_flow():
    def everything(window):
        check(window.title_tb.Text == "Changed 39 doors. Skipped 14.", "result: says %r" % window.title_tb.Text)
        check(window.reasons_tb.Text.startswith("9 - Owned by another user\n4 - Already"), "result: the reasons are not grouped")
        check(window.select_btn.Content == "Select 13 doors in Revit", "result: button says %r" % window.select_btn.Content)
        click(window.copy_btn)
        check(window.copy_btn.Content in ("Copied", "Clipboard busy, try again"), "result: Copy list says nothing")
        click(window.select_btn)

    check(result(everything, skipped_doors()) == [100 + i for i in range(9)] + [0, 1, 2, 3], "result: wrong elements selected")

    def two(window):
        for i in (0, 9):
            window.rows_lb.SelectedItems.Add(window.rows_lb.Items[i])
        settle(window)
        check(window.select_btn.Content == "Select 2 doors in Revit", "result: marking rows did not count")
        click(window.select_btn)

    check(result(two, skipped_doors()) == [100, 0], "result: the marked rows were not returned")
    check(result(lambda window: click(window.close_btn), skipped_doors()) == [], "result: Close selected something")

    def small(window):
        check(not window.rows_lb.IsVisible and window.ActualHeight < 220, "result: an empty list takes space")

    check(result(small, []) == [], "result: nothing skipped returned something")


def job_window(what_the_person_does, inputs=None):
    """The window of dbjob.run with a rename: the plan is real, the names are invented."""
    names = ["Level %d - Working" % i for i in range(1, 25)] + ["{3D}"]

    def check_plan(values):
        if values["find"] == "?":
            raise dbjob.Problem("Type another text.")
        if not values["find"]:
            return [None] * len(names)
        new = [n.replace(values["find"], values["replace"]) for n in names]
        new[-1] = dbjob.Skip("'A-{3D}' has a character Revit does not allow")
        return dbjob.settle(names, new, [1] * len(names))

    class Memory(object):
        saved = {"find": "Working", "replace": "Issued", "kind": "Sections"}

        def get(self, key, default=None):
            return self.saved.get(key, default)

        def set(self, key, value):
            self.saved[key] = value

    person[0] = what_the_person_does
    inputs = inputs or [dbjob.Text("find", "Find"), dbjob.Text("replace", "Replace with"),
              dbjob.Choice("kind", "View type", [("Floor plans", 1), ("Sections", 2)]), dbjob.Check("case", "Match case", True)]
    window = dbjob.make_window("Rename Views", names, names, check_plan, inputs, "view", None, "Rename", Memory())
    window.show_dialog()
    return window, Memory.saved


def job_flow():
    def person_types(window):
        boxes = [box for _field, box in window.boxes]
        check(window.ok_btn.Content == "Rename 24 views", "job: button says %r" % window.ok_btn.Content)
        check(window.values() == {"find": "Working", "replace": "Issued", "kind": 2, "case": True},
              "job: the inputs read as %r" % window.values())
        check(window.preview_lb.Items.Count == 25 and window.preview_lb.Items[24].after.startswith("Skipped"),
              "job: the skipped view is not last in the preview")
        for text, count in (("", 0), ("?", 0), ("Level 1 ", 1)):
            boxes[0].Text = text
            settle(window)
            check(window.ok_btn.IsEnabled == (count > 0), "job: button wrong for %r" % text)
        check(window.summary_tb.Text == "1 view will change. 1 skipped. 23 stay the same.",
              "job: the summary says %r" % window.summary_tb.Text)
        boxes[2].SelectedIndex = 0
        boxes[3].IsChecked = False
        click(window.ok_btn)

    window, saved = job_window(person_types)
    check(window.accepted is not None and window.accepted[0] == "Issued- Working", "job: OK did not return the plan")
    check(saved == {"find": "Level 1 ", "replace": "Issued", "kind": "Floor plans", "case": False},
          "job: the inputs were not remembered: %r" % saved)
    check(job_window(lambda window: window.Close())[0].accepted is None, "job: closing the window counted as OK")


def pictures():
    real = dbtheme.is_dark
    for dark, theme in ((False, "light"), (True, "dark")):
        dbtheme.is_dark = lambda dark=dark: dark
        rows = some_views()
        for i in (0, 2, 3):
            rows[i].ticked = True
        pick(lambda window: picture(window, "picklist-" + theme), rows)
        job_window(lambda window: picture(window, "job-" + theme), [        # the inputs of job_rename.py
            dbjob.Text("find", "Find"), dbjob.Text("replace", "Replace with"),
            dbjob.Text("prefix", "Prefix (optional)"), dbjob.Check("case", "Match case", True)])
        result(lambda window: picture(window, "result-" + theme), skipped_doors())
        result(lambda window: picture(window, "result-nothing-skipped-" + theme), [])
        person[0] = None
        dbprogress.WAIT = dbprogress.REPAINT = 0
        dbprogress.run("Updating 'Fire Rating'", range(1240), lambda i: i == 412 and picture(
            WPFWindow.last, "progress-" + theme), noun="door")
    dbtheme.is_dark = real


def run():
    os.environ["APPDATA"] = tempfile.mkdtemp()
    for flow in (dialog_flow, pick_flow, progress_flow, result_flow, job_flow, pictures):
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
