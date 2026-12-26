# -*- coding: utf-8 -*-
"""One call for the most common Revit tool: many items, one new value each. From db.Addin Builder.

The script says what the tool is about; dbjob does the rest: an optional tick list, a window with the
inputs and a live preview (now -> after, and why an item is skipped), borrowing in workshared models,
progress with Cancel, one undo step, Revit's warnings, and a result with the skipped items.

    import dbjob

    def plan(items, values):                     # called on every key press: only read, never write
        return [comment_of(d) + values["add"] for d in items]

    dbjob.run("Add to Comments", items=doors, plan=plan, write=set_comment, old=comment_of,
              noun="door", inputs=[dbjob.Text("add", "Text to add")])

plan gets the items that can be edited and returns one entry for each, in the same order: the new text, None (nothing to change) or
dbjob.Skip("reason"). Raise dbjob.Problem("Type a whole number.") when an input makes no sense.
write(item, new) changes or creates one thing. Return False when Revit refused it, or the new element
when it creates one. An error in write undoes that item only and lists it as skipped.

The layout is dbjob.xaml. Engine: IronPython 2.7 (pyRevit default).
"""
import os

import dbui

XAML_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dbjob.xaml")
TEMP = u"db-temp-"                 # first names in a rename where names must be unique


class Skip(object):
    """Leave this item as it is, and say why."""

    def __init__(self, reason):
        self.reason = reason


class Problem(Exception):
    """An input that cannot be used. The text is shown in the window and the button stays off."""


class Text(object):
    """A text box. The last-used value comes back next time."""

    def __init__(self, key, label, default=u""):
        self.key, self.label, self.default = key, label, default


class Check(Text):
    """A check box: True or False."""

    def __init__(self, key, label, default=False):
        Text.__init__(self, key, label, default)


class Choice(Text):
    """A drop-down list. options: [(text, value), ...]; plan gets the value."""

    def __init__(self, key, label, options):
        Text.__init__(self, key, label, options[0][0] if options else None)
        self.options = options


# --- the plan (no Revit calls) ----------------------------------------------------------------

def folded(text):
    return u"{}".format(text).strip().lower()


def merge(blocked, planned):
    """One entry per item: the reason it is blocked, or the next entry of the plan. plan() never sees a
    blocked item, so running numbers have no holes."""
    planned = list(planned)
    if len(planned) != len([reason for reason in blocked if not reason]):
        raise ValueError("plan must return one entry for each item it was given")
    entries = iter(planned)
    return [Skip(reason) if reason else next(entries) for reason in blocked]


def settle(old, new, groups=None, others=()):
    """The plan after the checks every tool needs. Returns one entry per item: text, None or Skip.

    old, new   the values now, and the merged plan
    groups     where values must be unique: one group per item (a view's type). None: no such rule
    others     (group, value) already used by elements that are not in the job
    """
    result = [None if not isinstance(after, Skip) and after == before else after for before, after in zip(old, new)]
    if groups is None:
        return result
    outside = set((group, folded(value)) for group, value in others)
    while True:                         # a skipped item keeps its name, which can block another one
        final = {}
        for i, entry in enumerate(result):
            name = entry if entry is not None and not isinstance(entry, Skip) else old[i]
            final.setdefault((groups[i], folded(name)), []).append(i)
        clash = [i for i, entry in enumerate(result) if entry is not None and not isinstance(entry, Skip)
                 and (len(final[(groups[i], folded(entry))]) > 1 or (groups[i], folded(entry)) in outside)]
        if not clash:
            return result
        for i in clash:
            result[i] = Skip(u"'{}' is already used".format(result[i]))


def all_or_nothing(entries, names):
    """For a run that changes everything or nothing: one skipped item keeps the button off."""
    for entry, name in zip(entries, names):
        if isinstance(entry, Skip):
            raise Problem(u"{}: {}. Nothing can be changed until this is solved.".format(name, entry.reason))
    return entries


def names_in_the_way(todo, old, groups):
    """The items whose present name another item is about to take. todo: [(index, new name), ...]"""
    wanted = {}
    for i, new in todo:
        wanted.setdefault((groups[i], folded(new)), set()).add(i)
    return set(i for i, _new in todo if wanted.get((groups[i], folded(old[i])), set()) - set([i]))


def is_change(entry):
    return entry is not None and not isinstance(entry, Skip)


def summary_text(entries, noun, plural=None):
    """'12 views will change. 3 skipped. 5 stay the same.'"""
    changes = len([e for e in entries if is_change(e)])
    skips = len([e for e in entries if isinstance(e, Skip)])
    same = len(entries) - changes - skips
    parts = [u"{} will change.".format(dbui.count_text(changes, noun, plural))]
    if skips:
        parts.append(u"{} skipped.".format(skips))
    if same:
        parts.append(u"{} {} the same.".format(same, "stays" if same == 1 else "stay"))
    return u" ".join(parts)


def preview_rows(names, old, entries):
    """Changes first, then the skipped ones with their reason. What stays the same is only counted."""
    rows = [dbui.PreviewRow(n, b, e) for n, b, e in zip(names, old, entries) if is_change(e)]
    return rows + [dbui.PreviewRow(n, b, u"Skipped: " + e.reason)
                   for n, b, e in zip(names, old, entries) if isinstance(e, Skip)]


# --- the model --------------------------------------------------------------------------------

def locked_reason(element, traps=True, in_groups=False):
    """Why this element cannot or should not be edited now, or None (cards 5 and 11)."""
    from pyrevit import DB
    doc = element.Document
    if traps:
        if not in_groups and element.GroupId != DB.ElementId.InvalidElementId:
            return "In a group - edit the group"
        option = element.DesignOption
        if option is not None and not option.IsPrimary:
            return u"In design option '{}' (not primary)".format(option.Name)
        if element.HasPhases() and element.DemolishedPhaseId != DB.ElementId.InvalidElementId:
            return "Demolished"
        if isinstance(element, DB.FamilyInstance) and element.SuperComponent is not None:
            return "Nested in another family"
    if doc.IsWorkshared:
        if DB.WorksharingUtils.GetCheckoutStatus(doc, element.Id) == DB.CheckoutStatus.OwnedByOtherUser:
            return u"Owned by {}".format(DB.WorksharingUtils.GetWorksharingTooltipInfo(doc, element.Id).Owner)
        return stale_reason(element)
    return None


def stale_reason(element):
    """Why a workshared element is out of date, or None. Ask again after borrowing: only then has Revit
    fetched the state from central, and writing to a stale element makes it refuse the whole commit."""
    from pyrevit import DB
    updates = DB.WorksharingUtils.GetModelUpdatesStatus(element.Document, element.Id)
    if updates in (DB.ModelUpdatesStatus.UpdatedInCentral, DB.ModelUpdatesStatus.DeletedInCentral):
        return "Changed in central - Reload Latest first"
    return None


def valid_name(text):
    """None, or a Skip: use it for names of views, types, sheets and other named elements."""
    from pyrevit import DB
    if not text.strip():
        return Skip("The new name is empty")
    if not DB.NamingUtils.IsValidName(text):
        return Skip(u"'{}' has a character Revit does not allow".format(text))
    return None


def borrow(doc, elements):
    """Borrow in one call before the transaction. Returns the ids now owned, as numbers."""
    import dbcompat
    from pyrevit import DB
    from System.Collections.Generic import List
    ids = List[DB.ElementId]()
    for element in elements:
        ids.Add(element.Id)
    return set(dbcompat.id_value(i) for i in DB.WorksharingUtils.CheckoutElements(doc, ids))


def warning_collector():
    """Keeps Revit's warnings for the result instead of one dialog each (card 4)."""
    from pyrevit import DB

    class Collector(DB.IFailuresPreprocessor):
        def __init__(self):
            self.warnings = []

        def PreprocessFailures(self, accessor):
            for failure in accessor.GetFailureMessages():
                if failure.GetSeverity() == DB.FailureSeverity.Warning:
                    self.warnings.append(failure.GetDescriptionText())
                    accessor.DeleteWarning(failure)
            return DB.FailureProcessingResult.Continue
    return Collector()


# --- the window -------------------------------------------------------------------------------

def make_window(title, names, old, check, inputs, noun, plural, verb, settings):
    """The window itself. Use run() unless you need to test it. check(values) returns the settled plan."""
    import dbtheme
    from pyrevit import forms
    from System.Windows import Thickness, Visibility
    from System.Windows.Automation import AutomationProperties
    from System.Windows.Controls import CheckBox, ComboBox, Label, TextBox

    class JobWindow(forms.WPFWindow):
        def __init__(self):
            forms.WPFWindow.__init__(self, XAML_FILE)
            dbtheme.apply(self)
            self.Title = title
            self.name_head_tb.Text = noun[:1].upper() + noun[1:]
            self.title_tb.Text = u"{}: {}".format(title, dbui.count_text(len(names), noun, plural))
            self.accepted = None
            self.boxes = [(field, self.add_input(field)) for field in inputs]
            if not inputs:
                self.inputs_sp.Visibility = Visibility.Collapsed
            self.refresh(None, None)
            (self.boxes[0][1] if inputs else self.ok_btn).Focus()

        def add_input(self, field):
            saved = settings.get(field.key, field.default)
            if isinstance(field, Check):
                box = CheckBox()
                box.Content = field.label
                box.IsChecked = bool(saved)
                box.Click += self.refresh
            else:
                label = Label()
                label.Content = field.label
                label.Padding = Thickness(0)
                label.Margin = Thickness(0, 0, 0, 4)
                self.inputs_sp.Children.Add(label)
                if isinstance(field, Choice):
                    box = ComboBox()
                    texts = [text for text, _value in field.options]
                    for text in texts:
                        box.Items.Add(text)
                    box.SelectedIndex = texts.index(saved) if saved in texts else 0
                    box.SelectionChanged += self.refresh
                else:
                    box = TextBox()
                    box.Text = u"{}".format(saved)
                    box.TextChanged += self.refresh
                label.Target = box
                AutomationProperties.SetLabeledBy(box, label)
            box.Margin = Thickness(0, 0, 0, 12)
            self.inputs_sp.Children.Add(box)
            return box

        def values(self):
            result = {}
            for field, box in self.boxes:
                if isinstance(field, Check):
                    result[field.key] = bool(box.IsChecked)
                elif isinstance(field, Choice):
                    result[field.key] = field.options[box.SelectedIndex][1] if field.options else None
                else:
                    result[field.key] = box.Text
            return result

        def refresh(self, sender, args):
            try:
                self.entries = check(self.values())
                text = summary_text(self.entries, noun, plural)
            except Problem as problem:
                self.entries = []
                text = u"{}".format(problem)
            count = len([e for e in self.entries if is_change(e)])
            self.summary_tb.Text = text
            self.preview_lb.ItemsSource = preview_rows(names, old, self.entries) if self.entries else []
            self.ok_btn.Content = u"{} {}".format(verb, dbui.count_text(count, noun, plural)) if count else verb
            self.ok_btn.IsEnabled = count > 0

        def ok_click(self, sender, args):
            for field, box in self.boxes:
                settings.set(field.key, box.Text if not isinstance(field, (Check, Choice)) else
                             bool(box.IsChecked) if isinstance(field, Check) else box.SelectedItem)
            self.accepted = self.entries
            self.Close()

    return JobWindow()


# --- the run ----------------------------------------------------------------------------------

def run(title, items, plan, write, old=None, name=None, noun="element", plural=None, verb="Change",
        inputs=(), choose=None, detail=None, unique=None, everyone=(), traps=True, done="Changed", note="", in_groups=False, together=False):
    """The whole tool. Returns the number of items changed (0 when the user cancelled).

    items     elements, or rows of a list when write creates something
    old       old(item): the value now, as text. Leave it out when the tool creates things
    name      name(item): what the preview calls it. Default: the element's Name and id
    choose    a question such as "Which views do you want to rename?" opens a tick list first.
              Selected elements start ticked; detail(item) is its second column
    unique    unique(item): where values must be unique, for example the view type. Set it for a rename.
              everyone: all elements that share the rule, also those not in the job. old is needed
    traps     False: also change elements in groups, secondary options, demolished or nested ones
    in_groups True: elements in groups too. Only for a parameter that varies by group instance
    together  True: when one item cannot be changed, none is. For a sequence of numbers
    done      the word in the result: "Renamed 12 views."
    note      a line for the end of the result
    """
    import dbcompat
    import dbprogress
    import dbresult
    from pyrevit import revit, DB, forms, script

    doc = revit.doc
    items = list(items)

    def stop(text):
        forms.alert(text, title=title, exitscript=True)

    def is_element(item):
        return isinstance(item, DB.Element)

    if doc.IsReadOnly:
        stop("This model is read-only. Nothing was changed.")
    if not items:
        stop(u"There are no {} to work on.".format(plural or noun + "s"))
    old = old or (lambda item: u"")
    name = name or (lambda item: u"{} [{}]".format(dbcompat.name_of(item), dbcompat.id_value(item.Id)))
    blocked = dict((id(item), locked_reason(item, traps, in_groups) if is_element(item) else None) for item in items)

    if choose:
        import dbpick
        selected = set(dbcompat.id_value(i) for i in revit.uidoc.Selection.GetElementIds())
        rows = [dbpick.Row(name(item), value=item, detail=detail(item) if detail else u"", note=blocked[id(item)],
                           ticked=is_element(item) and dbcompat.id_value(item.Id) in selected) for item in items]
        items = dbpick.choose(choose, rows, verb="Choose", noun=noun, plural=plural)
        if not items:
            return 0

    names = [name(item) for item in items]
    before = [old(item) for item in items]
    groups = others = None
    if unique:
        groups = [unique(item) for item in items]
        inside = set(dbcompat.id_value(item.Id) for item in items)
        others = [(unique(e), old(e)) for e in everyone if dbcompat.id_value(e.Id) not in inside]

    def check(values):
        reasons = [blocked[id(item)] for item in items]
        free = [item for item, reason in zip(items, reasons) if not reason]
        entries = settle(before, merge(reasons, plan(free, values)), groups, others or ())
        return all_or_nothing(entries, names) if together else entries

    window = make_window(title, names, before, check, inputs, noun, plural, verb, dbui.Settings(title))
    window.show_dialog()
    if window.accepted is None:
        return 0

    todo = [(i, entry) for i, entry in enumerate(window.accepted) if is_change(entry)]
    skipped = [(i, entry.reason) for i, entry in enumerate(window.accepted) if isinstance(entry, Skip)]

    borrowed = False
    if doc.IsWorkshared and not doc.IsDetached:
        elements = [items[i] for i, _new in todo if is_element(items[i])]
        if elements:
            try:
                owned = borrow(doc, elements)
            except Exception as error:
                script.get_logger().debug(u"{}".format(error))
                stop("Nothing was changed. The elements could not be borrowed from the central model. "
                     "Reload Latest and run again.")
            free = []
            for i, new in todo:
                reason = None
                if is_element(items[i]):
                    borrowed = borrowed or dbcompat.id_value(items[i].Id) in owned
                    reason = stale_reason(items[i]) if dbcompat.id_value(items[i].Id) in owned else "Could not be borrowed"
                if reason:
                    skipped.append((i, reason))
                else:
                    free.append((i, new))
            todo = free

    still = " The elements stay borrowed until you synchronize or relinquish them." if borrowed else ""

    def first_reason():
        return u"Nothing was changed. {}: {}.{}".format(names[skipped[0][0]], skipped[0][1], still)

    if together and skipped:
        stop(first_reason())

    changed, made = [], []
    waiting = names_in_the_way(todo, before, groups) if unique else set()

    def one(pair):
        i, new = pair
        part = DB.SubTransaction(doc)
        part.Start()
        try:
            answer = write(items[i], new)
            if answer is False:
                raise ValueError("refused")
            if part.Commit() != DB.TransactionStatus.Committed:
                raise ValueError("refused")
        except Exception as error:
            script.get_logger().debug(u"{}".format(error))
            if part.HasStarted() and not part.HasEnded():
                part.RollBack()
            if i in waiting:                    # still has its temporary name: give the old one back
                write(items[i], before[i])      # an error here undoes the whole run
            skipped.append((i, u"Revit refused '{}'".format(new)))
            if together:
                raise ValueError(names[i])          # undoes the whole run
            return
        changed.append(i)
        if is_element(answer):
            made.append(answer)

    collector = warning_collector()
    finished, kept = True, False
    transaction = DB.Transaction(doc, title)
    transaction.Start()
    try:
        options = transaction.GetFailureHandlingOptions()
        options.SetFailuresPreprocessor(collector)
        transaction.SetFailureHandlingOptions(options)
        for i in waiting:                       # so another element can take the name this one gives up
            write(items[i], u"{}{}".format(TEMP, dbcompat.id_value(items[i].Id)))
        finished = dbprogress.run(title, todo, one, noun=noun, plural=plural)
        if finished and changed:
            kept = transaction.Commit() == DB.TransactionStatus.Committed
        else:
            transaction.RollBack()
    except Exception as error:
        script.get_logger().debug(u"{}".format(error))
        if transaction.HasStarted() and not transaction.HasEnded():
            transaction.RollBack()
        stop(first_reason() if together and skipped else
             "Nothing was changed. The run stopped before it finished, and everything was undone." + still)

    words = plural or noun + "s"
    if not finished:
        text = u"Cancelled. No {} were changed.".format(words)
    elif changed and not kept:
        text = "Nothing was changed. Revit did not keep the change."
    else:
        text = dbresult.headline(len(changed), len(skipped), noun, plural, verb=done)
    lines = []
    if kept:
        kinds = sorted(set(collector.warnings), key=lambda w: (-collector.warnings.count(w), w))
        lines += [u"Revit warning ({}x): {}".format(collector.warnings.count(w), w) for w in kinds[:3]]
        if len(kinds) > 3:
            lines.append(u"and {} of Revit warning".format(dbui.count_text(len(kinds) - 3, "more kind")))
        lines += [note] if note else []
        lines.append("One Ctrl+Z undoes this whole change.")
    elif still:
        lines.append(still.strip())
    if dbcompat.environment_note():
        lines.append(dbcompat.environment_note())
    rows = [dbresult.Row(names[i], reason, value=items[i].Id if is_element(items[i]) else None)
            for i, reason in skipped] if finished else []
    chosen = dbresult.show(title, text, rows, noun=noun, plural=plural, note=u"\n".join(lines))
    if chosen:
        revit.get_selection().set_to(chosen)
    elif kept and made:
        revit.get_selection().set_to([element.Id for element in made])
    return len(changed) if kept else 0
