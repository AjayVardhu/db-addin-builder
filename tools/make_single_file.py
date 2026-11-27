"""Build dist/db-addin-builder-all-in-one.md: the skill and every reference in one file.

For people who can only attach a single file to a chat assistant.
Run from the repository root: python tools/make_single_file.py
"""
from pathlib import Path
import re

root = Path(__file__).resolve().parents[1]
skill = root / "skills" / "db-addin-builder"
out = root / "dist" / "db-addin-builder-all-in-one.md"

body = (skill / "SKILL.md").read_text(encoding="utf-8")
body = re.sub(r"\A---\n.*?\n---\n", "", body, flags=re.S)          # drop frontmatter
order = re.findall(r"references/([\w-]+\.md)", body)
seen = []
for name in order:
    if name not in seen:
        seen.append(name)

parts = [
    "# db.Addin Builder - all in one file\n",
    "Follow these rules whenever you write, fix, review or plan a tool for Autodesk Revit. "
    "Where the text says to read `references/<name>.md`, that section is further down in this same file.\n",
    body.split("\n", 1)[1] if body.lstrip().startswith("# ") else body,
]
for name in seen:
    text = (skill / "references" / name).read_text(encoding="utf-8")
    text = re.sub(r"^# ", "# references/" + name + " - ", text, count=1)
    parts.append("\n---\n\n" + text)

out.parent.mkdir(exist_ok=True)
out.write_text("\n".join(parts), encoding="utf-8")
print("Wrote", out.relative_to(root), "-", len(out.read_text(encoding="utf-8")), "characters")
