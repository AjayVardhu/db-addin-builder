#!/usr/bin/env python3
# db-check: skip-file -- a Python 3 tool of this repository, not Revit code
"""Build dist/db-addin-builder-skill.zip: the skill folder, ready to upload in Claude (Settings, Skills).

  python tools/make_skill_zip.py

Run it after changing anything in skills/. tests/check_package.py fails when the zip is out of date.
"""
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "db-addin-builder"
ZIP = ROOT / "dist" / "db-addin-builder-skill.zip"


def files():
    return [p for p in sorted(SKILL.rglob("*")) if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"]


def content():
    """{name in the zip: bytes}. Line ends are made the same on every computer; .cmd keeps Windows ones, .xz is packed data."""
    out = {}
    for path in files():
        data = path.read_bytes()
        if path.suffix not in (".cmd", ".xz"):
            data = data.replace(b"\r\n", b"\n")
        out[(Path(SKILL.name) / path.relative_to(SKILL)).as_posix()] = data
    return out


def main():
    with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_DEFLATED) as target:
        for name, data in content().items():
            info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))      # same input, same file
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            target.writestr(info, data)
    print("Wrote %s - %d files, %d KB" % (ZIP.relative_to(ROOT), len(content()), ZIP.stat().st_size // 1024))


if __name__ == "__main__":
    main()
