# -*- coding: utf-8 -*-
"""Interface helpers shared by every button in this extension. From db.Addin Builder.

What is here:
  choose_scope    ask what to work on when nothing is selected: pick now, active view, whole model
  Settings        remember the last-used values of a tool, per user
  group_reasons   turn a long skip list into "reason - how many"
  count_text      "1 door" / "42 doors"
  PreviewRow      one line of a preview list: element, value now, value after

The parts that do not touch Revit (Settings, group_reasons, count_text, scope_options) run in any
Python, so they can be tested outside Revit. Engine in Revit: IronPython 2.7 (pyRevit default).
"""
import io
import json
import os

PICK = "Pick elements now"
VIEW = "Active view"
MODEL = "Whole model"


def count_text(count, singular, plural=None):
    """1 -> '1 door', 42 -> '42 doors'."""
    return "{} {}".format(count, singular if count == 1 else (plural or singular + "s"))


class PreviewRow(object):
    """One line of the preview in ui.xaml. The names are the ones the XAML binds to."""

    def __init__(self, name, before, after):
        self.name = name
        self.before = before if before != "" else "(empty)"
        self.after = after if after != "" else "(empty)"


def scope_options(view_count, model_count, noun="element"):
    """The choices to offer when nothing is selected, most local first, each with its count.
    A count of None leaves that choice out. Returns a list of (label, key)."""
    options = [(PICK, PICK)]
    if view_count is not None:
        options.append(("{} ({})".format(VIEW, count_text(view_count, noun)), VIEW))
    if model_count is not None:
        options.append(("{} ({})".format(MODEL, count_text(model_count, noun)), MODEL))
    return options


def group_reasons(skipped):
    """[(element, reason), ...] -> [(reason, how many), ...], the most common reason first."""
    counts = {}
    order = []
    for _element, reason in skipped:
        if reason not in counts:
            counts[reason] = 0
            order.append(reason)
        counts[reason] += 1
    return sorted([(reason, counts[reason]) for reason in order],
                  key=lambda pair: (-pair[1], order.index(pair[0])))


def to_json(value):
    """JSON text with every non-ASCII character written as \\uXXXX.

    Used instead of json.dumps, which fails in IronPython 2.7.12 on text with accented letters
    such as u-umlaut ("'unknown' codec can't decode byte 0xfc"). Reading with json.load is fine.
    Handles text, numbers, True, False, None, lists and dictionaries with text keys.
    """
    if value is None:
        return u"null"
    if value is True:
        return u"true"
    if value is False:
        return u"false"
    if isinstance(value, (int, float)) or type(value).__name__ == "long":
        return u"{!r}".format(value).rstrip("L")
    if isinstance(value, dict):
        return u"{" + u", ".join(to_json(u"{}".format(key)) + u": " + to_json(value[key])
                                 for key in sorted(value)) + u"}"
    if isinstance(value, (list, tuple)):
        return u"[" + u", ".join(to_json(item) for item in value) + u"]"
    out = [u'"']
    for ch in u"{}".format(value):
        code = ord(ch)
        if ch in u'"\\':
            out.append(u"\\" + ch)
        elif 32 <= code < 127:
            out.append(ch)
        elif code > 0xFFFF:                       # outside the basic plane: two escapes
            code -= 0x10000
            out.append(u"\\u{:04x}\\u{:04x}".format(0xD800 + (code >> 10), 0xDC00 + (code & 0x3FF)))
        else:
            out.append(u"\\u{:04x}".format(code))
    out.append(u'"')
    return u"".join(out)


class Settings(object):
    """Last-used values of one tool, kept per user in %APPDATA%. Never project data.

        settings = dbui.Settings("Set Comments")
        value = settings.get("value", "CHECKED")
        settings.set("value", value)        # saved at once

    A missing or damaged file gives the defaults; a failed save never stops the tool.
    """

    def __init__(self, tool_name, folder=None):
        base = folder or os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "MyRevitTools")
        safe = "".join(ch if ch.isalnum() else "_" for ch in tool_name) or "tool"
        self.path = os.path.join(base, safe + ".settings.json")
        self._values = {}
        self.last_error = None        # why the last load or save failed, for the log; None when it worked
        try:
            with io.open(self.path, "r", encoding="utf-8") as handle:
                loaded = json.load(handle)
            if isinstance(loaded, dict):
                self._values = loaded
        except Exception as error:    # no file yet, a damaged file, no access: start from the defaults
            self.last_error = "{}: {}".format(type(error).__name__, error)

    def get(self, key, default=None):
        return self._values.get(key, default)

    def set(self, key, value):
        self._values[key] = value
        try:
            folder = os.path.dirname(self.path)
            if not os.path.isdir(folder):
                os.makedirs(folder)
            with io.open(self.path, "w", encoding="utf-8") as handle:
                handle.write(to_json(self._values))
            self.last_error = None
            return True
        except Exception as error:    # IronPython can raise .NET errors here that are not IOError
            self.last_error = "{}: {}".format(type(error).__name__, error)
            return False


def choose_scope(title, category=None, noun="element"):
    """What to work on. Returns (elements, scope words), or (None, None) when the user backs out.

    category: one DB.BuiltInCategory, or a list of them for "all doors and windows".
    With a selection: the selection (only the given categories, when given).
    With no selection: the user chooses - pick now, active view, or whole model - and each choice
    shows how many elements it holds. Whole model is offered only when a category is given.
    Do every pick before the transaction starts (card 9), so call this first.
    """
    from pyrevit import revit, DB, forms

    doc = revit.doc
    categories = [] if category is None else list(category) if isinstance(category, (list, tuple)) else [category]
    wanted = [DB.ElementId(one) for one in categories]

    def keep(elements):
        if not wanted:
            return list(elements)
        return [el for el in elements if el.Category and el.Category.Id in wanted]

    selected = list(revit.get_selection().elements)
    if selected:
        kept = keep(selected)
        ignored = len(selected) - len(kept)
        words = "selection" if not ignored else "selection ({} ignored)".format(count_text(ignored, "other element"))
        return kept, words

    def collect(view_id=None):
        found = []
        for one in categories or [None]:                # one collector for each category
            collector = DB.FilteredElementCollector(doc, view_id) if view_id else DB.FilteredElementCollector(doc)
            if one is not None:
                collector = collector.OfCategory(one)
            found.extend(collector.WhereElementIsNotElementType())
        return found

    in_view = collect(doc.ActiveView.Id)
    in_model = collect() if categories else None
    options = scope_options(len(in_view), None if in_model is None else len(in_model), noun)
    labels = dict(options)
    choice = forms.CommandSwitchWindow.show(
        [label for label, _key in options],
        message="Nothing is selected. Work on:")
    key = labels.get(choice)
    if key == PICK:
        picked = revit.pick_elements("Select {}s, then click Finish (Esc to cancel)".format(noun))
        if not picked:
            return None, None
        return keep(picked), "picked elements"
    if key == VIEW:
        return in_view, "active view"
    if key == MODEL:
        return in_model, "whole model"
    return None, None
