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

    # the reference setup: only the engine can differ on this machine
    env = dbcompat.environment()
    assert env["revit"] == 2024 and env["pyrevit"] == "6.5.4.26228+1146", env
    reference_engine = iron and sys.version_info[:2] == (2, 7)
    parts = dbcompat.differences(env)
    if reference_engine:
        assert parts == [] and dbcompat.environment_note(env) == "", parts
    else:
        assert parts == ["{} {}".format(env["engine"], env["python"])], parts
        assert dbcompat.environment_note(env).startswith("Running in Revit 2024 | pyRevit 6.5.4.26228+1146 | ")
    print("reference setup on this engine: {}  ->  note: {!r}".format(dbcompat.environment_text(env), dbcompat.environment_note(env)))

    # another Revit year and another pyRevit release: both are named, and the line to send back is there
    host.version, version.text = "2026", "7.1.0.26319+1907"
    note = dbcompat.environment_note()
    assert note.startswith("Running in Revit 2026 | pyRevit 7.1.0.26319+1907 | "), note
    assert note.endswith("send this line with it."), note
    assert dbcompat.differences()[:2] == ["Revit 2026", "pyRevit 7.1.0.26319+1907"], dbcompat.differences()

    # a patch release of the reference line is not a difference
    host.version, version.text = "2024", "6.5.5.26237+2044"
    assert [p for p in dbcompat.differences() if p.startswith(("Revit", "pyRevit"))] == []

    # nothing can be read: no exception, and the note says what is missing
    host.version, version.text = "not a year", None
    env = dbcompat.environment()
    assert env["revit"] is None and env["pyrevit"] == "", env
    assert dbcompat.differences(env)[:2] == ["Revit (year not read)", "pyRevit (version not read)"], dbcompat.differences(env)
    assert dbcompat.environment_note(env).startswith("Running in Revit ? | pyRevit ? | ")
    # model_key: the same name for every user's local copy of a workshared or cloud model
    class FakePath(object):
        def __init__(self, text):
            self.text = text

    class FakeUtils(object):
        @staticmethod
        def ConvertModelPathToUserVisiblePath(path):
            return path.text

    class FakeDB(object):
        ModelPathUtils = FakeUtils

    class Doc(object):
        def __init__(self, cloud=False, workshared=False, path="", title="Untitled"):
            self.IsModelInCloud, self.IsWorkshared, self.PathName, self.Title = cloud, workshared, path, title

        def GetCloudModelPath(self):
            return FakePath("Autodesk Docs://Tower/Tower.rvt")

        def GetWorksharingCentralModelPath(self):
            return FakePath(r"\\server\Tower.rvt")

    saved_db, dbcompat.DB = dbcompat.DB, FakeDB
    assert dbcompat.model_key(Doc(cloud=True, workshared=True, path="C:/cache/x.rvt")) == "Autodesk Docs://Tower/Tower.rvt"
    assert dbcompat.model_key(Doc(workshared=True, path="C:/Users/ajay/Tower_ajay.rvt")) == r"\\server\Tower.rvt"
    assert dbcompat.model_key(Doc(path="C:/Models/House.rvt")) == "C:/Models/House.rvt"
    assert dbcompat.model_key(Doc(title="Project1")) == "Project1"
    dbcompat.DB = saved_db
    print("dbcompat environment helpers OK")
finally:
    for name in list(sys.modules):
        if name not in before:
            del sys.modules[name]
