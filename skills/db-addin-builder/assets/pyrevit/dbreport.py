# -*- coding: utf-8 -*-
"""A read-only report with several checks, in pyRevit's output window. From db.Addin Builder.

    import dbreport

    def empty_marks():
        return [("Doors", u"Level 1", [door.Id, ...]), ...]        # rows: text or numbers, ids last

    dbreport.show("Health Report", [("Doors without a Mark", ["Category", "Level"], empty_marks)])

Each check is (title, column names, function). The function returns rows; the last entry of a row is one
ElementId, a list of them, or None, and becomes a link that selects them. When the number found is not the number
of rows, return (number, rows). A check that fails says so and the
others go on, so an error never looks like "none found".
"""
import dbui

MAX_IDS = 50            # pyRevit cannot build a link of 2000 characters or more
MAX_ROWS = 500          # longer tables make the window slow


def plain(text):
    """Text from the model without the characters pyRevit's tables read as formatting."""
    text = u" ".join(u"{}".format(text).split())
    return u"".join(u"&#{};".format(ord(c)) if c in u"&\\`*_[]<>|#" else c for c in text)


def link(output, ids):
    if ids is None:
        return u""
    ids = list(ids) if isinstance(ids, (list, tuple, set)) or hasattr(ids, "Count") else [ids]
    if len(ids) < 2:
        return output.linkify(ids[0]) if ids else u""
    some = ids[:MAX_IDS]
    return output.linkify(some, title=u"Select {}{}".format(
        len(some), u" of {}".format(len(ids)) if len(ids) > len(some) else u""))


def show(title, checks, note=""):
    from pyrevit import revit, forms, script
    import dbcompat
    doc = revit.doc
    if doc is None or doc.IsFamilyDocument:
        forms.alert("Open a project model first.", title=title, exitscript=True)
    output, results = script.get_output(), []
    for name, columns, check in checks:
        try:
            found = check()
            count, rows = found if isinstance(found, tuple) else (len(found), found)
        except Exception as error:
            script.get_logger().debug(u"{}: {}".format(name, error))
            count, rows = "Could not check", None
        results.append((name, columns, count, rows))
    output.set_title(title)
    output.print_md(u"# {}: {}".format(title, plain(doc.Title)))
    output.print_table([[plain(name), count] for name, _columns, count, _rows in results], columns=["Check", "Found"])
    output.print_md("Nothing was changed. Linked models are not checked." + (
        " Elements on closed worksets can be missing." if doc.IsWorkshared else ""))
    for name, columns, _count, rows in results:
        output.print_md(u"## {}".format(name))
        if not rows:
            output.print_md("None found." if rows is not None else
                            "This check could not run. Ctrl+click the button to see the error.")
            continue
        output.print_table([[plain(cell) for cell in row[:-1]] + [link(output, row[-1])] for row in rows[:MAX_ROWS]],
                           columns=list(columns) + ["Select"])
        if len(rows) > MAX_ROWS:
            output.print_md(u"The first {} of {} are shown.".format(MAX_ROWS, dbui.count_text(len(rows), "row")))
    for line in (note, dbcompat.environment_note()):
        if line:
            output.print_md(line)
