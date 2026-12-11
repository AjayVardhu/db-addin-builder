# -*- coding: utf-8 -*-
# db-check: skip-file -- a test of the helper, not a Revit tool
"""Run the parts of dbui.py that do not touch Revit, in the engine pyRevit uses.

  mono <IronPython 2.7.12>/net45/ipy.exe tests/ipy_dbui.py      (or: python tests/ipy_dbui.py)

Written for Python 2.7 and 3. Proves the helper in that engine; proves nothing inside Revit.
"""
import io
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "skills", "db-addin-builder", "assets", "pyrevit"))
import dbui  # noqa: E402

print(sys.version)
assert dbui.count_text(1, "door") == "1 door" and dbui.count_text(2, "door") == "2 doors"
assert [key for _label, key in dbui.scope_options(3, None)] == [dbui.PICK, dbui.VIEW]
assert dbui.scope_options(3, 90, "door")[2][0] == "Whole model (90 doors)"
assert dbui.group_reasons([(1, "a"), (2, "b"), (3, "b")]) == [("b", 2), ("a", 1)]

folder = tempfile.mkdtemp()
try:
    first = dbui.Settings("Set Comments / v2", folder=folder)
    assert first.get("value", "d") == "d"
    assert first.set("value", u"Geprüft") is True, first.last_error
    assert first.set("count", 3) is True, first.last_error
    again = dbui.Settings("Set Comments / v2", folder=folder)
    assert again.get("value") == u"Geprüft", repr(again.get("value"))
    assert again.get("count") == 3
    with io.open(first.path, "w", encoding="utf-8") as handle:
        handle.write(u"{ not json")
    assert dbui.Settings("Set Comments / v2", folder=folder).get("value", "d") == "d"
    blocked = dbui.Settings("x", folder=os.path.join(first.path, "sub"))
    assert blocked.set("value", 1) is False
    assert blocked.last_error
finally:
    shutil.rmtree(folder)
# to_json: every character survives, the text is plain ASCII, and json can read it back
import json  # noqa: E402
ACCENT = b"Gepr\xc3\xbcft \xe4\xb8\xad".decode("utf-8")     # u-umlaut and a Chinese character
sample = {"value": ACCENT + u' "q" \\ end', "n": 3, "f": 1.5, "yes": True, "none": None, "list": [1, u"a", False]}
text = dbui.to_json(sample)
assert all(ord(ch) < 127 for ch in text), text
assert json.loads(text) == sample, text
if ".net" in sys.version.lower() and sys.version_info[0] == 2:      # IronPython 2.7: record why to_json exists
    try:
        json.dumps({"value": ACCENT})
        failed = False
    except Exception as error:
        failed = True
        print("json.dumps on accented text in this engine: {}: {}".format(type(error).__name__, error))
    assert failed, "json.dumps now works here; to_json may no longer be needed"
    try:                                     # the message for one accented letter, for the error decoder
        json.dumps({"value": b"Gepr\xc3\xbcft".decode("utf-8")})
        print("json.dumps on u-umlaut alone in this engine: no error")
    except Exception as error:
        print("json.dumps on u-umlaut alone in this engine: {}: {}".format(type(error).__name__, error))
print("dbui helpers OK")
