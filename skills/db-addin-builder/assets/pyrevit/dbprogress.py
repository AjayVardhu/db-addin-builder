# -*- coding: utf-8 -*-
"""A progress window with Cancel, for one job on many elements. From db.Addin Builder.

    import dbprogress

    def write(door):
        ...                            # one element; Revit calls are fine here

    t = DB.Transaction(doc, "Update doors")
    t.Start()
    try:
        finished = dbprogress.run("Updating doors", doors, write, noun="door")
        if not finished:
            t.RollBack()               # "Cancelled. No doors were changed."
        else:
            kept = t.Commit() == DB.TransactionStatus.Committed
    except Exception:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        raise

run returns True when every item was done and False when the user cancelled. An error in the work
closes the window and comes out of run, so the except above still rolls back.

The first second runs with no window, so a short job never flashes one. After that the window is modal:
Windows keeps Revit's own window closed to clicks until the run ends. The work stays on Revit's thread,
inside the command (card 6). The layout is dbprogress.xaml, the look is dbtheme.
Engine: IronPython 2.7 (pyRevit default).
"""
import os
import time

import dbtheme

XAML_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dbprogress.xaml")
WAIT = 1.0           # seconds of work before the window opens
REPAINT = 0.1        # seconds between two repaints; painting for every element would slow the run


def progress_text(done, total, noun, plural=None):
    """'412 of 5,000 doors'."""
    return u"{:,} of {:,} {}".format(done, total, noun if total == 1 else (plural or noun + "s"))


def make_window(title, items, start, work, noun, plural=None, note=""):
    """The window itself. Use run() unless you need to test it."""
    from pyrevit import forms
    from System import Action
    from System.Windows.Threading import DispatcherPriority

    class ProgressWindow(forms.WPFWindow):
        def __init__(self):
            forms.WPFWindow.__init__(self, XAML_FILE)
            dbtheme.apply(self)
            self.Title = title
            self.title_tb.Text = title
            self.note_tb.Text = note
            self.bar.Maximum = len(items)
            self.done = start
            self.running = True
            self.cancelled = False
            self.error = None
            self.paint()
            self.ContentRendered += self.work_through
            self.Closing += self.closing

        def paint(self):
            self.bar.Value = self.done
            self.count_tb.Text = progress_text(self.done, len(items), noun, plural)

        def let_windows_in(self):
            """Draw the window and read a click on Cancel."""
            self.Dispatcher.Invoke(DispatcherPriority.Background, Action(lambda: None))

        def work_through(self, sender, args):
            painted = 0
            try:
                while self.done < len(items) and not self.cancelled:
                    if time.time() - painted >= REPAINT:
                        self.paint()
                        self.let_windows_in()
                        painted = time.time()
                        if self.cancelled:
                            break
                    work(items[self.done])
                    self.done += 1
            except Exception as error:      # kept, and raised again by run() when the window has closed
                self.error = error
            self.running = False
            self.Close()

        def closing(self, sender, args):
            """Cancel, Esc and the X all come here: stop after the current element, then close."""
            if self.running:
                args.Cancel = True
                self.cancelled = True
                self.cancel_btn.IsEnabled = False
                self.cancel_btn.Content = "Stopping..."

        def cancel_click(self, sender, args):
            self.Close()

    return ProgressWindow()


def run(title, items, work, noun="element", plural=None, note="Cancel undoes what was done so far."):
    """Call work(item) for every item. True: all done. False: the user cancelled, so roll back.

    note is the line under the count: say what Cancel leaves behind. For a job that only reads:
    note="The model is not changed."
    """
    items = list(items)
    done, began = 0, time.time()
    while done < len(items) and time.time() - began < WAIT:
        work(items[done])
        done += 1
    if done == len(items):
        return True
    window = make_window(title, items, done, work, noun, plural, note)
    window.show_dialog()
    if window.error is not None:
        raise window.error
    return window.done == len(items)
