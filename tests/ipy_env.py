# -*- coding: utf-8 -*-
# db-check: skip-file -- a test of the helper, not a Revit tool
"""Run the "where am I running" part of dbcompat.py in any Python engine, with stand-ins for pyRevit.

  <engine> tests/ipy_env.py        (IronPython 2.7, IronPython 3.4, CPython 3)

Written for Python 2.7 and 3. Proves the helper's logic in that engine; proves nothing inside Revit.
"""
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "skills", "db-addin-builder", "assets", "pyrevit"))
before = dict(sys.modules)


class HostApp(object):
    version = "2024"

    def is_newer_than(self, year):
        return int(self.version) > year


class Version(object):
    text = "6.5.4.26228+1146"

    def get_formatted(self):
        if self.text is None:
            raise RuntimeError("version file not found")
        return self.text


def stand_in(name, **members):
    module = types.ModuleType(name)
    for key, value in members.items():
        setattr(module, key, value)
    sys.modules[name] = module
    return module


host, version = HostApp(), Version()
try:
    import clr  # noqa: F401  (real in IronPython)
except ImportError:
    stand_in("clr")
try:
    from System import Double  # noqa: F401
except ImportError:
    stand_in("System", Double=float)
stand_in("pyrevit", HOST_APP=host, DB=object(),
         versionmgr=stand_in("pyrevit.versionmgr", get_pyrevit_version=lambda: version))

try:
    import dbcompat

    print(sys.version)
    # the engine name agrees with the program that is running this file (ipy.exe or python.exe)
    iron = os.path.basename(sys.executable or "").lower().startswith("ipy")
    assert dbcompat.engine_name() == ("IronPython" if iron else "CPython"), (dbcompat.engine_name(), sys.executable)
    print("sys.platform here: " + sys.platform)

    assert dbcompat.version_pair("6.5.4.26228+1146") == (6, 5)
    assert dbcompat.version_pair("v7.1.0") == (7, 1)
    assert dbcompat.version_pair("") is None and dbcompat.version_pair(None) is None
    assert dbcompat.version_pair("develop") is None

    # the combination the starters ran in: only the engine can differ on this machine
    env = dbcompat.environment()
    assert env["revit"] == 2024 and env["pyrevit"] == "6.5.4.26228+1146", env
    tested_engine = iron and sys.version_info[:2] == (2, 7)
    parts = dbcompat.untested_parts(env)
    if tested_engine:
        assert parts == [] and dbcompat.untested_note(env) == "", parts
    else:
        assert parts == ["{} {}".format(env["engine"], env["python"])], parts
        assert "Not yet tested with" in dbcompat.untested_note(env)
    print("as tested in Revit: {}  ->  note: {!r}".format(dbcompat.environment_text(env), dbcompat.untested_note(env)))

    # another Revit year and another pyRevit release: both are named, and the line to send back is there
    host.version, version.text = "2026", "7.1.0.26319+1907"
    note = dbcompat.untested_note()
    assert "Revit 2026" in note and "pyRevit 7.1.0.26319+1907" in note, note
    assert "Revit 2026 | pyRevit 7.1.0.26319+1907 | " in note, note
    assert "Revit 2024 with pyRevit 6.5 and IronPython 2.7" in note, note

    # a patch release of the tested line is not reported
    host.version, version.text = "2024", "6.5.5.26237+2044"
    assert [p for p in dbcompat.untested_parts() if p.startswith(("Revit", "pyRevit"))] == []

    # nothing can be read: no exception, and the note says what is missing
    host.version, version.text = "not a year", None
    env = dbcompat.environment()
    assert env["revit"] is None and env["pyrevit"] == "", env
    note = dbcompat.untested_note(env)
    assert "Revit (year not read)" in note and "pyRevit (version not read)" in note, note
    assert "Revit ? | pyRevit ? | " in note, note
    print("dbcompat environment helpers OK")
finally:
    for name in list(sys.modules):
        if name not in before:
            del sys.modules[name]
