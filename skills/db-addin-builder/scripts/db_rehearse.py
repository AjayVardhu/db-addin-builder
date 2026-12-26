#!/usr/bin/env python3
# db-check: skip-file -- a Python 3 tool of this skill, not Revit code
"""Rehearse a pyRevit script outside Revit: run all of it on a small model full of traps, and report what it did.

  python db_rehearse.py <script.py, .pushbutton or .extension folder>
  python db_rehearse.py <script.py> --year 2026 --type "Prefix=A-" --param "Fire Zone=1" --file list.xlsx

It runs the real script, once for each situation: a normal model, a selection, a model shared with colleagues,
Revit refusing the change, an error halfway, the user backing out of each dialog, an empty model, a second run.
After each run it compares the model with what it was before, and with what the tool told the user.

The Revit in it is a stand-in (db_model.py): types, members and arguments are the real ones of that year, the
behaviour of the common members is written by hand. A script that needs more stops with "not rehearsed", and
nothing is guessed. It does not replace the check in Revit. It RUNS the script: use it for code you have read.
Exit code: 1 when there is an ERROR.
"""
import argparse
import os
import re
import sys
import traceback
from pathlib import Path

import db_api
import db_model
from db_model import NotRehearsed, World

LIBRARY = os.path.normcase(os.path.dirname(os.__file__))
TOUCH_WORDS = {"group": "is in a group", "option": "is in a secondary design option", "demolished": "is demolished",
               "nested": "is nested in another family", "issued": "is a sheet that was already issued", "unplaced": "is a room with no place"}


def changes(before, after):
    """[(element, what, old, new)] between two states of the model."""
    out = []
    for number, (label, values) in after.items():
        if number not in before:
            out.append((label, "created", "", "", number))
            continue
        for name in sorted(values):
            old = before[number][1].get(name)
            if old != values[name]:
                out.append((before[number][0], name, old, values[name], number))
    out += [(label, "deleted", "", "", number) for number, (label, _v) in before.items() if number not in after]
    seen, short = set(), []
    for one in out:                                 # a field and the parameter that shows it are one change
        if (one[4], one[2], one[3]) not in seen or one[1] in ("created", "deleted"):
            seen.add((one[4], one[2], one[3]))
            short.append(one)
    return short


def shown(value):
    return "(empty)" if value in (None, "None", "") else "'%s'" % value


def line_of(error, script):
    """The deepest line of the tool's own code in an error."""
    lines = [f for f in traceback.extract_tb(error.__traceback__) if os.path.basename(f.filename) not in ("db_model.py", "db_api.py")
             and not f.filename.startswith("<") and not os.path.normcase(f.filename).startswith(LIBRARY)]
    if not lines:
        return ""
    own = [f for f in lines if os.path.abspath(f.filename) == script] or lines
    last = lines[-1]
    text = "%s:%d" % (os.path.basename(own[-1].filename), own[-1].lineno)
    return text if last is own[-1] else text + ", in %s:%d" % (os.path.basename(last.filename), last.lineno)


class Run(object):
    def __init__(self, api, path, options, name, rounds=1, **how):
        self.name = name
        self.world = World(api, options.year, name, answers=options.answers, file=options.file, params=options.params, view=options.view, **how)
        self.before, self.after, self.problem = db_model.play(self.world, path, rounds)
        self.where = line_of(self.problem, self.world.script) if self.problem else ""
        self.changed = changes(self.before, self.after[-1] if rounds == 1 else self.after[0])
        self.stopped = isinstance(self.problem, NotRehearsed)
        self.left_open = [t._d["name"] for t in self.world.open]

    def last_words(self):
        """What the user is told after Revit has answered."""
        end = self.world.commits + self.world.refused
        return [text for _kind, text, when in self.world.told if when == end and end] or []


def judge(run, normal, add):
    """The findings of one run. add(level, text)."""
    w = run.world
    if run.stopped:
        return
    if run.problem is not None:
        clean = w.fail_at and not run.changed and not run.left_open
        bare = w.empty and not run.changed and not run.left_open
        add("WARN" if clean or bare else "ERROR", "the script stops with an error at %s: %s: %s%s" % (
            run.where, type(run.problem).__name__, str(run.problem).rstrip("."), ". Everything is undone, and the user sees only a Python error" if clean else ". Say in a sentence what the model lacks" if bare else ""))
    python = [t for _k, t, _w in w.told if re.search(r"object has no attribute '\w+'|is not defined\b|unexpected keyword argument", t)]
    if python and run.problem is None:
        add("ERROR", "the script hides an error and shows it to the user: \"%s\"" % python[0][:140])
    for line, name, storage, given in w.ignored[:1]:
        add("ERROR", "line %d: Set(%s) on '%s', which stores %s. Set is for a value of the parameter's own type; Revit returns False, "
            "nothing changes, and the script does not look%s" % (line, given, name, storage, ". It then says: \"%s\"" % w.told[-1][1][:80] if w.told else ""))
    if run.left_open:
        add("ERROR", "the transaction '%s' is left open. Revit undoes it and shows the user a warning." % run.left_open[0])
    if run.problem is not None and run.changed and w.fail_at:
        add("ERROR", "after the error the model stays half changed: %d change(s) kept" % len(run.changed))
    if len(w.undo) > 1:
        add("ERROR", "one click makes %d entries in the Undo list (%s). Use one Transaction, or a TransactionGroup with Assimilate()." % (
            len(w.undo), ", ".join(w.undo[:3])))
    if w.cancelled and w.commits > w.cancel_mark:
        none = [c for c in run.changed if "None" in str(c[3]) and "None" not in str(c[2])]
        if none:
            add("ERROR", "the user backed out, and the tool wrote %s into the model: %s %s" % (shown(none[0][3]), none[0][0], none[0][1]))
        else:
            add("WARN" if w.cancel_soft else "ERROR", "the user backed out, and the tool changed the model all the same (%d changes)%s" % (
                len(run.changed), ". Is that wanted here?" if w.cancel_soft else ""))
    if w.foreign_hit:
        add("ERROR", "it writes to elements a colleague owns or has changed (%s). Revit then refuses the whole run." % w.foreign_hit)
    if (w.refuse or w.foreign_hit) and w.refused and run.problem is None:
        words = run.last_words()
        said = words and normal is not None and words == normal.last_words()
        if said and normal.changed:
            add("ERROR", "Revit kept nothing, and the tool still says: \"%s\". Check that Commit() returned Committed." % words[-1][:110])
        elif not words:
            add("WARN", "Revit kept nothing and the user is not told")
    if w.warning_dialogs and w.name == "normal model":
        add("NOTE", "Revit shows its warning dialog: %s" % w.warnings[-1])
    if w.name in ("normal model", "with a selection"):
        hit = {}
        for _label, _what, _old, _new, number in run.changed:
            kind = w.traps.get(number, (None,))[0]
            if kind in TOUCH_WORDS:
                hit.setdefault(kind, run.before[number][0] if number in run.before else _label)
        for kind, label in hit.items():
            add("WARN", "it changes an element that %s: %s" % (TOUCH_WORDS[kind], label))
        outside = [c for c in run.changed if c[4] in run.before and c[4] not in w.selected]
        if w.selected and outside and not w.asks and len(run.changed) == len(normal.changed):
            add("WARN", "four elements were selected; it ignored that and changed others (%s) without asking" % outside[0][0])
        if run.changed and not w.told:
            add("WARN", "it changes the model and tells the user nothing")


def rehearse(api, path, options):
    """Every situation. Returns ([(run, [findings])], the reason it could not be rehearsed or None)."""
    out = []

    def go(name, rounds=1, normal=None, **how):
        run = Run(api, path, options, name, rounds, **how)
        run.world.foreign_hit = foreign(run) if run.world.workshared else ""
        found = []
        judge(run, normal, lambda level, text: found.append((level, text)))
        out.append((run, found))
        return run, found
    first, _found = go("normal model")
    if first.stopped:
        return out, first
    go("with a selection", select=True, normal=first)
    go("shared with colleagues", workshared=True, normal=first)
    if first.changed:
        go("Revit refuses the change", refuse=True, normal=first)
        if first.world.writes > 2:
            go("an error halfway", fail_at=max(2, first.world.writes // 2), normal=first)
    for number, label in enumerate(first.world.asks[:6], 1):
        go("user backs out of \"%s\"" % label[:50], cancel_at=number, normal=first)
    go("empty model", empty=True, normal=first)
    if first.changed and first.problem is None:
        again, found = go("run twice", rounds=2, normal=first)
        second = changes(again.after[0], again.after[-1]) if len(again.after) > 1 else []
        found[:] = [f for f in found if "Undo list" not in f[1]]
        if second:
            found.append(("NOTE", "a second run changes the model again: %s" % ", ".join(
                "%s %s %s -> %s" % (c[0], c[1], shown(c[2]), shown(c[3])) if c[1] != "created" else c[0] + " created" for c in second[:2])))
    return out, None


def foreign(run):
    """The elements of colleagues the run wrote to while Revit still had to answer."""
    w = run.world
    names = [run.before[n][0] + " " + w.traps[n][1] for n in w.touched if n in w.traps and w.traps[n][0] in ("owned", "stale") and n in run.before]
    return ", ".join(names[:2]) if names and w.refused else ""


def report(path, runs, stopped, year):
    errors, printed = 0, {}
    print("Rehearsal of %s, Revit %d (a stand-in, not Revit)" % (path, year))
    for run, found in runs:
        w = run.world
        stopped = stopped or run.stopped
        if run.stopped:
            result = "NOT REHEARSED from %s on. Missing in the stand-in: %s" % (run.where or "the start", run.problem)
        elif not run.changed:
            result = "nothing changed"
        else:
            kinds = {}
            for one in run.changed:
                kinds[one[1]] = kinds.get(one[1], 0) + 1
            result = "%d changes (%s), %d in the Undo list" % (len(run.changed), ", ".join("%s %d" % k for k in sorted(kinds.items())), len(w.undo))
        print("\n%s: %s" % (w.name, result))
        if w.name == "normal model":
            for label, what, old, new, _n in run.changed[:4]:
                print("    %s: %s" % (label, what if what in ("created", "deleted") else "%s %s -> %s" % (what, shown(old), shown(new))))
        words = run.last_words() or [t for _k, t, _w in w.told][-2:]
        if words and not run.stopped:
            print("    tells the user: %s" % " | ".join(t[:120] for t in words[:3]))
        again = 0
        for level, text in found:
            same = re.sub(r"\d+", "#", text)
            if same in printed:
                again += 1
            else:
                printed[same] = w.name
                print("  %s %s" % (level, text))
            errors += level == "ERROR"
        if again:
            print("  (%d finding(s) as above)" % again)
    notes = sorted({n for run, _f in runs for n in run.world.notes})
    soft = sorted({n.split("(")[0] for run, _f in runs for n in run.world.soft if not n.startswith("window.")})
    if notes:
        print("\nThe stand-in could not play this faithfully:\n  - " + "\n  - ".join(notes[:8]))
    if soft:
        print("\nNot real here: " + ", ".join(soft[:8]))
    if not stopped and not any(run.changed for run, _f in runs) and "Transaction" in open(runs[0][0].world.script, encoding="utf-8", errors="replace").read():
        print("\nThe script can write, and no situation reached a change. Give what it needs: --type, --param, --view or --file.")
    if stopped:
        print("\nOnly part of the script was rehearsed. Check the rest by reading, and in Revit.")
    print("\n%d error(s) in %d situations. This is a rehearsal: the check in Revit still comes last." % (errors, len(runs)))
    return errors


def readable(path):
    """The reason a script cannot be read, or None."""
    try:
        with open(str(path), encoding="utf-8-sig", errors="replace") as handle:
            db_model.compiled(handle.read(), str(path))
    except SyntaxError as error:
        return str(error)
    return None


def quick(api, path, year=2024):
    """For db_finish.py: only what was found. Returns the number of errors."""
    options = argparse.Namespace(year=year, answers={}, params={}, file=None, view=None)
    if readable(path):
        print("Rehearsal: the script could not be read (%s)" % readable(path))
        return 1
    runs, stopped = rehearse(api, str(path), options)
    if stopped:
        print("Rehearsal: stopped at %s. Missing in the stand-in: %s. See: db_rehearse.py --help" % (stopped.where, stopped.problem))
        return 0
    seen, errors = set(), 0
    for run, found in runs:
        for level, text in found:
            errors += level == "ERROR"
            if re.sub(r"\d+", "#", text) not in seen and level != "NOTE":
                print("Rehearsal, %s: %s %s" % (run.world.name, level, text))
            seen.add(re.sub(r"\d+", "#", text))
    print("Rehearsal: %d situations on a stand-in for Revit, %d error(s), %s in the normal one." % (
        len(runs), errors, "%d change(s)" % len(runs[0][0].changed) if runs[0][0].changed else "no change"))
    return errors


def pairs(items):
    return dict(i.split("=", 1) if "=" in i else (i, "") for i in items)


def scripts(path):
    path = Path(path)
    if path.is_file():
        return [path]
    return sorted(p for p in path.rglob("*script.py") if ".pushbutton" in str(p) or p.parent == path)


def main(argv=None):
    db_api.any_console()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("paths", nargs="+")
    parser.add_argument("--year", type=int, default=2024)
    parser.add_argument("--type", action="append", default=[], metavar="LABEL=TEXT", help="what the user types or chooses, by label")
    parser.add_argument("--param", action="append", default=[], metavar="NAME=VALUE", help="a project parameter (text) every element has")
    parser.add_argument("--view", help="the view or sheet that is open, for example A103")
    parser.add_argument("--file", help="the file the user picks")
    options = parser.parse_args(argv)
    options.answers, options.params = pairs(options.type), pairs(options.param)
    options.file = os.path.abspath(options.file) if options.file else None
    api = db_api.Api()
    if options.year not in api.years:
        parser.error("the index holds Revit %d to %d" % (api.years[0], api.years[-1]))
    found = [s for p in options.paths for s in scripts(p)]
    if not found:
        parser.error("no script.py found")
    errors = 0
    for path in found:
        if readable(path):
            print("%s: NOT REHEARSED. It could not be read: Python 2 forms this tool does not know, or a syntax fault (%s)\n" % (path, readable(path)))
            errors += 1
            continue
        runs, stopped = rehearse(api, str(path), options)
        errors += report(path.name if len(found) == 1 else path.parent.name, runs, stopped, options.year)
        print("")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
