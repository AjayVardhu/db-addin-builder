#!/usr/bin/env python3
# db-check: skip-file -- a Python 3 tool of this repository, not Revit code
"""Build skills/db-addin-builder/scripts/revit_api.xz from the log of the "API index" workflow.

  gh api repos/<owner>/<repo>/actions/jobs/<job id>/logs > api.log
  python tools/make_api_index.py api.log

One line per type or member, with the years it exists in and the years it is obsolete in, each as a
bit mask (bit 0 = 2021). Names and signatures only: no text from Autodesk's documentation.
"""
import base64
import lzma
import re
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "skills" / "db-addin-builder" / "scripts" / "revit_api.xz"


def main(path):
    log = Path(path).read_text(encoding="utf-8", errors="replace")
    text = lzma.decompress(base64.b64decode("".join(re.findall(r"\bAPI (\S+)", log)))).decode("utf-8")
    years, types = [], {}
    for line in text.split("\n"):
        part = line.split("\t")
        if part[0] == "Y":
            years.append("%s=%s" % (part[1], part[2]))
            bit = 1 << (len(years) - 1)
        elif part[0] == "T":
            members = types.setdefault(part[1], {})
            key = ("T", part[2], part[3], part[4])
        elif line:
            key = tuple(part[:-1])
        if line and part[0] != "Y":
            seen = members.setdefault(key, [0, 0])
            seen[0] |= bit
            if "o" in part[-1]:
                seen[1] |= bit
    rows = ["#" + " ".join(years)]
    for name in sorted(types):
        items = sorted(types[name].items(), key=lambda i: (i[0][0] != "T", i[0]))
        rows.append(">" + name)
        rows += ["\t".join(key) + "\t%d\t%d" % tuple(mask) for key, mask in items]
    OUT.write_bytes(lzma.compress(("\n".join(rows) + "\n").encode("utf-8"), preset=9 | lzma.PRESET_EXTREME))
    print("Wrote %s: %d types, %d lines, %d KB" % (OUT.name, len(types), len(rows), OUT.stat().st_size // 1024))


if __name__ == "__main__":
    main(sys.argv[1])
