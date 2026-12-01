"""The engine-independent test scripts also run in the normal test run (CPython 3)."""
import runpy
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


class EngineScripts(unittest.TestCase):
    def test_environment_helper(self):
        runpy.run_path(str(HERE / "ipy_env.py"), run_name="__main__")

    def test_engine_probe(self):
        runpy.run_path(str(HERE / "engine_probe.py"), run_name="__main__")

    def test_starters_parse(self):
        runpy.run_path(str(HERE / "parse_assets.py"), run_name="__main__")


if __name__ == "__main__":
    unittest.main()
