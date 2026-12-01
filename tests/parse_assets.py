# db-check: skip-file -- a test, not a Revit tool
"""Every pyRevit starter and helper must parse in the engine that runs this file.

  <engine> tests/parse_assets.py        (IronPython 2.7, IronPython 3.4, CPython 3)
"""
import ast
import glob
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
files = sorted(glob.glob(os.path.join(HERE, "..", "skills", "db-addin-builder", "assets", "pyrevit", "*.py")))
assert len(files) >= 6, files
for path in files:
    with open(path, "rb") as handle:
        ast.parse(handle.read(), path)
print("parsed in Python {}.{}: {} files".format(sys.version_info[0], sys.version_info[1], len(files)))
