# -*- coding: utf-8 -*-
"""A searchable tick list: sheets, views, types, families, levels. From db.Addin Builder.

    import dbpick
    rows = [dbpick.Row(v.Name, value=v.Id, detail="1:{}".format(v.Scale)) for v in views]
    chosen = dbpick.choose("Which views go on sheet A-101?", rows, verb="Place", noun="view")
    if not chosen:                 # Cancel, Esc or the X
        script.exit()

choose returns the values of the ticked rows in the order shown, or None when the user backs out.
A row that cannot be chosen stays visible and says why:  dbpick.Row("Level 1", note="Already on A-102")

It only collects a choice and is modal: open it before the transaction, write after it returns.
The layout is dbpick.xaml, the look is dbtheme. Engine: IronPython 2.7 (pyRevit default).
"""
import os

import dbtheme
import dbui

XAML_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dbpick.xaml")


class Row(object):
    """One line. note: why it cannot be chosen (None when it can)."""

    def __init__(self, name, value=None, detail="", ticked=False, note=None):
        self.name = name
        self.value = name if value is None else value
        self.note = note
        self.detail = note or detail
        self.can_tick = note is None
        self.ticked = bool(ticked) and self.can_tick


def matches(row, text):
    """True when every word of the search text is somewhere in the row, in any order and case."""
    line = u"{} {}".format(row.name, row.detail).lower()
    return all(word in line for word in text.lower().split())


def button_text(verb, count, noun, plural=None):
    """'Place 12 views', or just the verb while nothing is ticked."""
    return u"{} {}".format(verb, dbui.count_text(count, noun, plural)) if count else verb


def status_text(rows, shown):
    """'3 of 40 ticked', and a warning when the search hides ticked rows."""
    ticked = [row for row in rows if row.ticked]
    text = u"{} of {} ticked".format(len(ticked), len(rows))
    visible = set(id(row) for row in shown)
    hidden = len([row for row in ticked if id(row) not in visible])
    if hidden:
        text += u" ({} not shown by this search)".format(hidden)
    return text


def tick(rows, on):
    """Tick or clear every row that can be chosen."""
    for row in rows:
        if row.can_tick:
            row.ticked = on


def make_window(title, rows, verb, noun, plural=None):
    """The window itself. Use choose() unless you need to test it."""
    from pyrevit import forms
    from System.Windows import RoutedEventHandler
    from System.Windows.Controls.Primitives import ButtonBase
    from System.Windows.Input import Key

    class PickWindow(forms.WPFWindow):
        def __init__(self):
            forms.WPFWindow.__init__(self, XAML_FILE)
            dbtheme.apply(self)
            self.Title = verb + " " + (plural or noun + "s")
            self.title_tb.Text = title
            self.accepted = False
            self.shown = list(rows)
            self.search_tb.TextChanged += self.search_changed
            self.rows_lb.PreviewKeyDown += self.key_down
            self.rows_lb.AddHandler(ButtonBase.ClickEvent, RoutedEventHandler(self.row_clicked))
            self.search_changed(None, None)
            self.search_tb.Focus()

        def refresh(self):
            """Draw the ticks again and say what the button would do."""
            self.rows_lb.Items.Refresh()
            count = len([row for row in rows if row.ticked])
            self.status_tb.Text = status_text(rows, self.shown)
            self.ok_btn.Content = button_text(verb, count, noun, plural)
            self.ok_btn.IsEnabled = count > 0

        def search_changed(self, sender, args):
            self.shown = [row for row in rows if matches(row, self.search_tb.Text)]
            self.rows_lb.ItemsSource = self.shown
            self.refresh()

        def row_clicked(self, sender, args):
            self.refresh()              # the check box has already changed its row

        def key_down(self, sender, args):
            """Space ticks the selected rows: Shift or Ctrl selects several."""
            if args.Key != Key.Space:
                return
            chosen = [row for row in self.rows_lb.SelectedItems if row.can_tick]
            tick(chosen, not all(row.ticked for row in chosen))
            self.refresh()
            args.Handled = True

        def all_click(self, sender, args):
            tick(self.shown, True)      # only what the search shows
            self.refresh()

        def none_click(self, sender, args):
            tick(self.shown, False)
            self.refresh()

        def ok_click(self, sender, args):
            self.accepted = True
            self.Close()

    return PickWindow()


def choose(title, rows, verb="Use", noun="element", plural=None):
    """Show the list. Returns the values of the ticked rows, or None when the user backs out."""
    rows = list(rows)
    window = make_window(title, rows, verb, noun, plural)
    window.show_dialog()
    return [row.value for row in rows if row.ticked] if window.accepted else None
