# -*- coding: utf-8 -*-
"""The result window: what changed, what did not and why. From db.Addin Builder.

    import dbresult
    rows = [dbresult.Row(door.Name, reason, value=door.Id) for door, reason in skipped]
    ids = dbresult.show("Set Fire Rating", dbresult.headline(39, 3, "door"), rows, noun="door",
                        note="One Ctrl+Z undoes this whole change.")
    if ids:
        revit.get_selection().set_to(ids)

show returns the values of the rows the user wants selected in Revit, or an empty list. Rows are sorted
by the most common reason. Copy list puts the rows on the clipboard as columns that paste into Excel.

Open it after the transaction has ended, and pass a headline that is true: count only after Commit has
returned Committed. When Revit did not keep the change, or the user cancelled, pass that sentence instead:
"Cancelled. No doors were changed."
The layout is dbresult.xaml, the look is dbtheme. Engine: IronPython 2.7 (pyRevit default).
"""
import os

import dbtheme
import dbui

XAML_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dbresult.xaml")


class Row(object):
    """One line. value: what show() returns for it, usually an ElementId (None: cannot be selected)."""

    def __init__(self, name, reason, value=None):
        self.name = name
        self.reason = reason
        self.value = value


def headline(changed, skipped, noun="element", plural=None, verb="Changed"):
    """'Changed 39 doors. Skipped 3.'"""
    if not changed:
        start = "Nothing was changed."
        return start + (" Skipped {}.".format(dbui.count_text(skipped, noun, plural)) if skipped else "")
    return "{} {}. Skipped {}.".format(verb, dbui.count_text(changed, noun, plural), skipped)


def by_reason(rows):
    """The rows with the most common reason first; the order inside one reason is kept."""
    order = [reason for reason, _count in dbui.group_reasons([(row, row.reason) for row in rows])]
    return sorted(rows, key=lambda row: order.index(row.reason))


def reasons_text(rows, most=4):
    """'2 - Owned by another user', one line per reason."""
    groups = dbui.group_reasons([(row, row.reason) for row in rows])
    lines = [u"{} - {}".format(count, reason) for reason, count in groups[:most]]
    if len(groups) > most:
        lines.append(u"and {}".format(dbui.count_text(len(groups) - most, "more reason")))
    return u"\n".join(lines)


def table_text(rows):
    """Tab-separated lines, one per row: they paste into Excel as two columns."""
    def cell(text):
        return u" ".join(u"{}".format(text).split())
    return u"\r\n".join(u"{}\t{}".format(cell(row.name), cell(row.reason)) for row in rows)


def make_window(title, text, rows, noun, plural=None, note=""):
    """The window itself. Use show() unless you need to test it."""
    from pyrevit import forms
    from System.Windows import Clipboard, SizeToContent, Visibility

    class ResultWindow(forms.WPFWindow):
        def __init__(self):
            forms.WPFWindow.__init__(self, XAML_FILE)
            dbtheme.apply(self)
            self.Title = title
            self.title_tb.Text = text
            self.note_tb.Text = note
            self.chosen = []
            if rows:
                self.reasons_tb.Text = reasons_text(rows)
                self.rows_lb.ItemsSource = rows
                self.rows_lb.SelectionChanged += self.count_rows
                self.count_rows(None, None)
            else:                               # nothing to list: a small window with the sentence
                for part in (self.reasons_tb, self.list_grid, self.select_btn, self.copy_btn):
                    part.Visibility = Visibility.Collapsed
                self.MinHeight = 0
                self.SizeToContent = SizeToContent.Height
            self.close_btn.Focus()

        def wanted(self):
            """The rows marked in the list, or all of them when none is marked."""
            marked = list(self.rows_lb.SelectedItems) or rows
            return [row for row in marked if row.value is not None]

        def count_rows(self, sender, args):
            count = len(self.wanted())
            self.select_btn.IsEnabled = count > 0
            self.select_btn.Content = u"Select {} in Revit".format(dbui.count_text(count, noun, plural)) if count \
                else "Select in Revit"

        def select_click(self, sender, args):
            self.chosen = [row.value for row in self.wanted()]
            self.Close()

        def copy_click(self, sender, args):
            try:
                Clipboard.SetText(table_text(rows))
                self.copy_btn.Content = "Copied"
            except Exception:                   # another program can hold the clipboard for a moment
                self.copy_btn.Content = "Clipboard busy, try again"

        def close_click(self, sender, args):
            self.Close()

    return ResultWindow()


def show(title, text, rows=(), noun="element", plural=None, note=""):
    """Show the result. Returns the values to select in Revit; an empty list when the user just closes it."""
    window = make_window(title, text, by_reason(list(rows)), noun, plural, note)
    window.show_dialog()
    return window.chosen
