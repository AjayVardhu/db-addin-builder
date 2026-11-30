# db.Addin Builder

**An open-source AI skill for building and reviewing Autodesk® Revit® tools.**

Use it to validate an idea, design an operator workflow, plan the architecture, implement or debug a command, review an existing add-in, or prepare a pilot. It starts at the stage you bring. By Ajay Vardhu · MIT · **0.6 public preview**.

> **Preview, not production certification.** Some pyRevit behavior was observed in Revit 2024.3. CI builds C# against Revit APIs for 2021–2027; that does not mean those builds have loaded or run in those hosts. Use a disposable synthetic model. Do not use the preview modeless or CSV write-back examples on live models.

## Start here

1. **If your assistant supports skills:** copy the whole [skill folder](skills/db-addin-builder/) into its skills directory, not just `SKILL.md`. Confirm the directory in your host's documentation.
2. **If your assistant is chat-only:** attach the [all-in-one guide](dist/db-addin-builder-all-in-one.md) or paste the short [prompt](PROMPT.md). [Chat-only instructions](COPILOT.md) explain Dynamo and no-install options.
3. **Give it one job:** name your Revit year, who runs the tool, and what must happen from click to result. Include a sanitized error, code snippet, screenshot or synthetic model description if you have one.

**First prompt:** “I use Revit 2024 and want to find doors with no Mark. Check if a schedule already solves this. If a tool is worthwhile, propose a read-only pyRevit pilot, a disposable test and a pass condition.”

## What you can bring

| Your stage | What the skill helps you produce |
|---|---|
| New idea | Compare the manual, native Revit and automation routes; decide whether to build, narrow, use what exists or test feasibility first. |
| Design and architecture | Choose scope and C#, pyRevit or Dynamo; trace model ownership, dependencies, deployment and the operator journey. |
| UI and UX | Review scope, preview, units, controls, keyboard flow, scaling and ribbon behavior. Separate what a screenshot shows from what needs a host test. |
| In-progress feature | Establish what already works, change the smallest useful slice, and recheck normal and edge cases. |
| Existing tool or bug | Trace the failing entry point, compare plausible causes, repair or review only what was requested, and give the shortest check. |
| Migration or release | Inventory Dynamo graphs, carry behavior across versions, distinguish compile from host evidence, and plan a reversible pilot. |

The rule cards cover modeless dispatch, transactions and Undo, units, failures, worksharing, progress and cancellation, versions, pyRevit, picking and performance. When stuck, the skill asks the assistant to cross-check the exact version or finding, run a small discriminating test if possible, and continue independent safe work. It keeps uncertain writes blocked and records what someone else needs to resume.

## Optional local tools

All five CLIs use the Python standard library and make no network requests. Scanners read the supplied paths. Generators write only to the requested output directory. Read the generated code and test it before using it.

| Tool | Use |
|---|---|
| `db_check.py` | Flag targeted Revit code patterns in Python, C#, project files or Dynamo graphs. A clean report is not an approval to run. |
| `db_decode.py` | Look up common errors and get a candidate cause, source and next check. |
| `db_dyn.py` | Inventory a Dynamo graph's version, nodes, engines, inputs and package dependencies. |
| `db_new_pyrevit.py` | Create a read or write starter bundle with ribbon icons and compatibility helpers. |
| `db_new_csharp.py` | Create a C# project with sample commands, build configuration, debug profiles and an installer for testing. |

Example from a checkout:

```sh
python skills/db-addin-builder/scripts/db_check.py path/to/your/extension
```

For automated reviews, the repo includes an [Action](action.yml), a [pre-commit hook](.pre-commit-hooks.yaml) and a [reusable build workflow](.github/workflows/revit-build.yml). Inspect and pin the revision you use. CSV encoding helpers are available for C# and pyRevit; helper tests do not establish safe Revit write-back.

## Evidence and independent review

| Evidence | What has been observed |
|---|---|
| **Ran in Revit** | On Revit 2024.3 with pyRevit 6.5.4 / IronPython 2.7.12: read-only door reporting, a 13-door change reverted in one Undo, and project-unit parsing in metric and imperial. The read/write starter parameter lookup was revised after those runs; **reruns are pending**. |
| **Compiled** | CI compiled the C# check harness and generated starter against Revit APIs for 2021–2027. CI also exercised the 2024 starter installer outside Revit. |
| **Tested outside Revit** | Package and script checks, generator tests, static scanner cases and CSV helper round trips under the runtimes recorded in the evidence log. |
| **Still pending in Revit** | Corrected modeless T4, current C# starter loading and behavior, worksharing and failure handling, other Revit years, and an end-to-end Excel/CSV test. The preview does not claim these passed. |

Read the dated [evidence log](TESTING.md), the [native test guide](revit-tests/TEST-SESSION.md), or the [runtime task set](benchmark/tasks.md). The [independent review protocol](benchmark/independent-review.md) explains how to compare the same prompts with and without the skill and report where it adds value, misses a case or makes an answer worse. The existing [static benchmark observation](benchmark/results/2026-11-27-claude-fable-5.2/README.md) is not proof of native reliability.

## Contribute

Try a read-only workflow or a disposable model. Report the exact Revit build, pyRevit/Dynamo version or C# runtime, the command, what you expected and what happened. Redact logs; do not attach client models, company files, or private project data. See [contribution guidance](CONTRIBUTING.md) and the [changelog](CHANGELOG.md).

[MIT License](LICENSE). db.Addin Builder is an independent project and is not affiliated with or endorsed by Autodesk. Autodesk and Revit are trademarks of Autodesk, Inc.
