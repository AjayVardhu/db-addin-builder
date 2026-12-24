"""Check the repository using only Python's standard library.

Run from the repository root: python tests/check_package.py
"""
from pathlib import Path
import re
import sys

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "benchmark"))
import check_static  # noqa: E402

skill = root / "skills" / "db-addin-builder"
body = (skill / "SKILL.md").read_text(encoding="utf-8")

# Frontmatter
front = re.match(r"---\nname: (\S+)\ndescription: (.+)\n---\n", body)
assert front, "SKILL.md frontmatter"
assert front.group(1) == skill.name, "name must match the folder"
assert len(front.group(2)) <= 1024, "description over 1024 characters"
assert len(body.splitlines()) < 300, "keep SKILL.md short"

# Every reference named in SKILL.md exists, and every reference file is named
named = set(re.findall(r"references/[\w-]+\.md", body))
for ref in named:
    assert (skill / ref).is_file(), ref
for path in (skill / "references").glob("*.md"):
    assert "references/" + path.name in named, path.name + " is not routed from SKILL.md"
    assert "**Status:**" in path.read_text(encoding="utf-8"), path.name + " has no status"

# Relative links in Markdown resolve
for doc in root.rglob("*.md"):
    if "dist" in doc.parts:
        continue
    prose = re.sub(r"```.*?```|`[^`\n]*`", "", doc.read_text(encoding="utf-8"), flags=re.S)
    for link in re.findall(r"\[[^\]]*\]\(([^)]+)\)", prose):
        if "://" not in link and not link.startswith("#"):
            assert (doc.parent / link.split("#")[0]).exists(), (doc.name, link)

# The paste-in prompt fits a Copilot agent's instruction limit
prompt = (root / "PROMPT.md").read_text(encoding="utf-8").split("---", 1)[1]
assert len(prompt) <= 8000, "PROMPT.md body is %d characters; limit 8000" % len(prompt)

# The all-in-one file is up to date with the skill
import subprocess
single = root / "dist" / "db-addin-builder-all-in-one.md"
before = single.read_text(encoding="utf-8") if single.exists() else ""
subprocess.check_output([sys.executable, str(root / "tools" / "make_single_file.py")])
assert single.read_text(encoding="utf-8") == before, "run tools/make_single_file.py and commit dist/"

# The zip for Claude.ai holds the skill as it is now, and the plugin files carry the package's version
import json
import zipfile
sys.path.insert(0, str(root / "tools"))
import make_skill_zip
with zipfile.ZipFile(str(make_skill_zip.ZIP)) as packed:
    held = {name: packed.read(name) for name in packed.namelist()}
assert held == make_skill_zip.content(), "run tools/make_skill_zip.py and commit dist/"
plugin = json.loads((root / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
market = json.loads((root / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
version = re.search(r'^version = "([^"]+)"', (root / "pyproject.toml").read_text(encoding="utf-8"), re.M).group(1)
assert plugin["version"] == version, "plugin.json version differs from pyproject.toml"
assert plugin["name"] == market["plugins"][0]["name"] == skill.name, "plugin name"

# The static checker separates a known-bad sample from a known-good one
bad = "foreach (var d in doors)\n{\n    using (var t = new Transaction(doc, \"x\"))\n    {\n    }\n}\n"
good = "using (var t = new Transaction(doc, \"Renumber doors\"))\n{\n    foreach (var d in doors)\n    {\n    }\n}\n"
assert check_static.check(3, bad), "bad sample should fail task 3"
assert not check_static.check(3, good), "good sample should pass task 3"
assert check_static.check(4, "double mm = feet * 304.8;"), "hard-coded unit should fail task 4"
assert check_static.check(5, 'x = f"Door {m}"\nforms.show_message(x)'), "py2 breakers should fail task 5"

print("Skill metadata, references, links and static checker passed.")
