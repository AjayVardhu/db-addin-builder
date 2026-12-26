# Security

## Reporting a problem

If you find a security problem in the scripts, the GitHub Action, the pre-commit hook or the C# starter (for example a path that lets a scanned file run code, or an installer step that writes where it should not), please do not open a public issue. Use GitHub's **Report a vulnerability** button on the repository's Security tab. You will get a reply within 7 days.

For a fault in generated Revit code that could damage a model (wrong elements changed, changes not undoable), a normal issue is fine, with a test model and the exact Revit build. Never attach client models or company files.

## What the project runs

- `db_api.py`, `db_check.py`, `db_decode.py` and `db_dyn.py` read the files you name and print a report. They do not run the code they read.
- `db_rehearse.py` **runs** the pyRevit script you give it, on your computer. While it runs, starting a program, using the network and changing files outside a temporary folder are stopped. It can still read your files. This is a guard against accidents, not a sandbox: use it only on code you wrote or have read. `db_finish.py` rehearses the newest button before it packs; `--no-rehearsal` turns that off.
- `db_new_pyrevit.py` and `db_new_csharp.py` write only into the folder given with `--out`.
- None of the scripts makes network calls or collects telemetry. They use Python's standard library only.
- The C# starter's `Install.cmd` copies the add-in into the current user's Revit add-ins folder, removes the "downloaded from the internet" mark from the copied files so Revit can load them, and writes one `.addin` manifest. No admin rights. Read it before running it.

## Supported versions

Only the newest commit on `main` and the newest release tag receive fixes during the preview.
