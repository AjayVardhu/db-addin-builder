#!/usr/bin/env python3
# db-check: skip-file -- a Python 3 tool of this skill, not Revit code
"""db.Addin Builder Dynamo graph inventory.

Reads a Dynamo .dyn file and lists what is in it, so a graph can be moved to a pyRevit
button, a C# add-in or a newer Revit year without guessing. Standard library only.

  python db_dyn.py graph.dyn             the inventory as text
  python db_dyn.py graph.dyn --json      the same as JSON
  python db_dyn.py graph.dyn --code      also print the code of every Python node

It reports: the Dynamo version that saved the graph, the run mode, what the user fills in,
every Python node with its engine and safety check result, the Revit nodes that need Revit
API code in the new tool, and the packages the graph cannot run without.

It reads the file only. It does not open Dynamo or Revit and changes nothing.
"""
import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import db_check  # noqa: E402

# Dynamo release -> the Revit year it ships with. From the Dynamo Primer "Host Integration Map".
SHIPS_WITH = [((2, 5), (2, 6), "2021"), ((2, 10), (2, 12), "2022"), ((2, 13), (2, 16), "2023"), ((2, 17), (2, 19), "2024"), ((3, 0), (3, 3), "2025"),
              ((3, 4), (3, 7), "2026"), ((4, 0), (4, 99), "2027")]

ENGINE_NOTES = {
    "IronPython2": "IronPython2 engine: from Dynamo 2.13 (Revit 2023) it is no longer part of Dynamo itself but a "
                   "separate package, DynamoIronPython2.7. Check that the package is installed on every machine, "
                   "or update the code to Python 3.",
    "CPython3": "CPython3 engine: Dynamo 4 (Revit 2027) replaces it with PythonNet3 and converts these nodes when "
                "the graph is opened, keeping a backup. Test the converted graph before relying on it.",
    "PythonNet3": "PythonNet3 engine: the default from Dynamo 4 (Revit 2027). In Dynamo 3.3 to 3.6 (Revit 2025, 2026) "
                  "it needs the PythonNet3 Engine package.",
}


def revit_year(version):
    found = re.match(r"(\d+)\.(\d+)", version or "")
    if not found:
        return ""
    release = (int(found.group(1)), int(found.group(2)))
    for low, high, year in SHIPS_WITH:
        if low <= release <= high:
            return year
    return ""


def short_type(concrete):
    """'CoreNodeModels.Input.IntegerSlider, CoreNodeModels' -> 'IntegerSlider'."""
    return (concrete or "?").split(",")[0].split(".")[-1]


def inventory(text):
    """Everything this tool reports about one graph, as a dictionary. Raises ValueError for a file
    that is not a Dynamo 2 or later graph."""
    stripped = text.lstrip("\ufeff \t\r\n")
    if stripped.startswith("<"):
        raise ValueError("This is a Dynamo 1.x graph (XML). Open it in a newer Dynamo and save it, "
                         "or paste the code of its Python nodes instead.")
    try:
        graph = json.loads(stripped)
    except ValueError:
        raise ValueError("This file is not a Dynamo graph: it is not valid JSON.")
    if not isinstance(graph, dict) or not isinstance(graph.get("Nodes"), list):
        raise ValueError("This file is not a Dynamo graph: it has no list of nodes.")

    view = graph.get("View") if isinstance(graph.get("View"), dict) else {}
    dynamo = view.get("Dynamo") if isinstance(view.get("Dynamo"), dict) else {}
    names = {item.get("Id"): item for item in (view.get("NodeViews") if isinstance(view.get("NodeViews"), list) else []) if isinstance(item, dict)}

    package_of = {}
    packages = []
    for item in (graph.get("NodeLibraryDependencies") if isinstance(graph.get("NodeLibraryDependencies"), list) else []):
        if not isinstance(item, dict):
            continue
        label = "%s %s" % (item.get("Name", "?"), item.get("Version", "")) if item.get("Version") else item.get("Name", "?")
        nodes = item.get("Nodes") if isinstance(item.get("Nodes"), list) else []
        packages.append({"name": label.strip(), "kind": item.get("ReferenceType", "Package"), "nodes": len(nodes)})
        for node_id in nodes:
            package_of[node_id] = label.strip()

    python_nodes, revit_nodes, other_nodes, custom_nodes = [], Counter(), Counter(), []
    inputs, outputs = [], []
    for node in graph["Nodes"]:
        if not isinstance(node, dict):
            continue
        node_id = node.get("Id")
        shown = names.get(node_id, {})
        name = shown.get("Name") or short_type(node.get("ConcreteType"))
        if shown.get("IsSetAsInput"):
            inputs.append(name)
        if shown.get("IsSetAsOutput"):
            outputs.append(name)

        concrete = node.get("ConcreteType") or ""
        signature = node.get("FunctionSignature") or ""
        if node.get("NodeType") == "PythonScriptNode" or concrete.startswith("PythonNodeModels"):
            code = node.get("Code") if isinstance(node.get("Code"), str) else ""
            findings = db_check.check_text(code, "dynamo") if code else []
            counts = Counter(item["severity"] for item in findings)
            python_nodes.append({
                "name": name, "id": (node_id or "?")[:8],
                "engine": node.get("Engine") or node.get("EngineName") or "IronPython2 (not stated; older graph)",
                "lines": len(code.splitlines()), "code": code,
                "errors": counts["ERROR"], "warnings": counts["WARN"], "notes": counts["NOTE"],
                "rules": sorted({item["rule"] for item in findings}),
            })
        elif "CustomNodes" in concrete:
            custom_nodes.append({"name": name, "package": package_of.get(node_id, "")})
        elif node_id in package_of:
            custom_nodes.append({"name": signature.split("@")[0] or name, "package": package_of[node_id]})
        elif signature.startswith("Revit.") or "Revit" in concrete:
            revit_nodes[signature.split("@")[0] or short_type(concrete)] += 1
        else:
            other_nodes[signature.split("@")[0] or short_type(concrete)] += 1

    version = dynamo.get("Version", "")
    notes = []
    if dynamo.get("RunType") and dynamo.get("RunType") != "Manual":
        notes.append("Run mode is %s: the graph can run again by itself and write twice. A button runs once per "
                     "click; until it is moved, set the run mode to Manual." % dynamo["RunType"])
    for engine in sorted({node["engine"].split(" ")[0] for node in python_nodes}):
        if engine in ENGINE_NOTES:
            notes.append(ENGINE_NOTES[engine])
    if packages or custom_nodes:
        notes.append("Package and custom nodes do not exist outside Dynamo. Each one must be rewritten with Revit API "
                     "calls in the new tool, or the step dropped. Ask the user what each one does if it is not clear.")
    if revit_nodes:
        notes.append("Dynamo's Revit nodes and geometry give numbers in the project's display units. The Revit API "
                     "works in internal feet. Convert every length, area and angle at the point it enters the new "
                     "code (references/units.md).")
    if any(key.startswith(("DSOffice.Data.", "DSOffice.")) or "Excel" in key for key in other_nodes):
        notes.append("The graph reads or writes Excel. See references/data-exchange.md for the pattern in the new tool.")
    if not inputs:
        notes.append("No node is marked as an input. Ask the user what they select or type before running it.")

    return {
        "name": graph.get("Name", ""), "description": graph.get("Description", ""),
        "dynamo_version": version, "revit_year": revit_year(version),
        "run_mode": dynamo.get("RunType", ""), "custom_node_definition": bool(graph.get("IsCustomNode")),
        "node_count": len(graph["Nodes"]), "inputs": inputs, "outputs": outputs,
        "python_nodes": python_nodes, "revit_nodes": dict(revit_nodes.most_common()),
        "other_nodes": dict(other_nodes.most_common()), "custom_nodes": custom_nodes,
        "packages": packages, "notes": notes,
    }


def as_text(path, data, show_code=False):
    out = ["db.Addin Builder - Dynamo graph inventory", "", "File: %s" % path]
    saved = "Saved with Dynamo %s" % (data["dynamo_version"] or "(version not stated)")
    if data["revit_year"]:
        saved += " (ships with Revit %s)" % data["revit_year"]
    out.append("%s  |  Run mode: %s  |  %d node(s)" % (saved, data["run_mode"] or "not stated", data["node_count"]))
    if data["custom_node_definition"]:
        out.append("This file defines a custom node, not a graph that runs by itself.")
    if data["description"]:
        out.append("Description: %s" % data["description"])

    out += ["", "What the user fills in (nodes marked Is Input): %s" % (", ".join(data["inputs"]) or "none marked"),
            "What it shows (nodes marked Is Output): %s" % (", ".join(data["outputs"]) or "none marked")]

    out += ["", "Python nodes: %d" % len(data["python_nodes"])]
    for number, node in enumerate(data["python_nodes"], 1):
        out.append("  %d. \"%s\"  engine %s, %d line(s); safety check: %d error(s), %d warning(s), %d note(s)%s"
                   % (number, node["name"], node["engine"], node["lines"], node["errors"], node["warnings"],
                      node["notes"], "  [%s]" % ", ".join(node["rules"]) if node["rules"] else ""))

    def listing(title, counted):
        out.extend(["", title])
        if not counted:
            out.append("  none")
        for name, count in counted.items():
            out.append("  %s%s" % (name, "  x%d" % count if count > 1 else ""))

    listing("Revit nodes (each needs Revit API code in the new tool):", data["revit_nodes"])
    out += ["", "Packages the graph needs:"]
    if not data["packages"]:
        out.append("  none recorded in the file")
    for package in data["packages"]:
        out.append("  %s  (%s, %d node(s))" % (package["name"], package["kind"], package["nodes"]))
    if data["custom_nodes"]:
        out += ["", "Custom and package nodes:"]
        for node in data["custom_nodes"]:
            out.append("  %s%s" % (node["name"], "  from %s" % node["package"] if node["package"] else ""))
    listing("Other nodes (lists, numbers, logic):", data["other_nodes"])

    out += ["", "Notes for moving this graph:"]
    out += ["  - %s" % note for note in data["notes"]] or ["  none"]
    out += ["", "Next: record what the graph does now on a test model, then follow references/upgrade.md.",
            "Details of the Python findings: python scripts/db_check.py \"%s\"" % path]
    if show_code:
        for node in data["python_nodes"]:
            out += ["", "----- Python node \"%s\" (%s) -----" % (node["name"], node["engine"]), node["code"]]
    return "\n".join(out) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description="List what is inside a Dynamo .dyn graph.")
    parser.add_argument("path", help="the .dyn file")
    parser.add_argument("--json", action="store_true", help="print JSON")
    parser.add_argument("--code", action="store_true", help="also print the code of every Python node")
    args = parser.parse_args(argv)

    path = Path(args.path)
    if not path.is_file():
        print("Not found: %s" % args.path, file=sys.stderr)
        return 2
    try:
        data = inventory(path.read_text(encoding="utf-8", errors="replace"))
    except ValueError as error:
        print(str(error), file=sys.stderr)
        return 2
    if args.json:
        if not args.code:
            for node in data["python_nodes"]:
                node.pop("code")
        print(json.dumps(data, indent=2))
    else:
        sys.stdout.write(as_text(args.path, data, args.code))
    return 0


if __name__ == "__main__":
    sys.exit(main())
