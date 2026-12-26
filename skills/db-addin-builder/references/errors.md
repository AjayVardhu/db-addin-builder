# Error decoder

**Status:** Each entry carries its own evidence level, as marked. No entry has been reproduced in Revit by this project yet.

Generated from `scripts/db_decode.py`. Do not edit by hand; run `python scripts/db_decode.py --md > references/errors.md`.

Use when someone pastes an error from Revit, pyRevit, Visual Studio or a build log. Match the exact text, then give the cause, the fix, the card and the check. If you can run code, run `python scripts/db_decode.py -` and paste the error instead of reading this file.

Evidence: `From docs` = in Autodesk or pyRevit documentation or source. `From forum` = seen in the Revit API forum or similar with an accepted answer. `Ran in Revit <year>` = reproduced by this project (TESTING.md). `Ran in IronPython 2.7.12` = reproduced by this project in pyRevit's default engine, outside Revit. `Reproduced in a build` = a compiler error this project got from a real build against the Revit API.

| Message contains | What it means | Card | Evidence |
|---|---|---|---|
| Starting a transaction from an external application running outside of API context is n... | Transaction started outside the Revit API context | references/threading.md (card 1) | From docs |
| Attempt to modify the model outside of transaction. | Model changed without an open transaction | references/transactions.md (card 2) | From docs |
| Starting a new transaction is not permitted. It could be because another transaction al... | A second transaction was started while one is open | references/transactions.md (card 2) | From docs |
| The current status of the transaction is not 'Started'. Transaction must be started bef... | Commit or RollBack called on a transaction that is not running | references/transactions.md (card 2) | From docs |
| The transaction's document is currently in failure mode. No transaction operations are ... | Transaction used while Revit is still handling warnings or errors | references/failures.md (card 4) | From docs |
| The referenced object is not valid, possibly because it has been deleted from the datab... | Using an element that no longer exists | references/architecture.md (A3) | From docs |
| raising document change event. | Model changed from inside a Revit event that does not allow changes | references/architecture.md (events) | From docs |
| Cannot modify the document for either a read-only external command is being executed, o... | Write attempted from a read-only command or while changes are disabled | references/transactions.md (card 2) | From forum |
| Transactions in linked documents are not permitted, for linked documents are not allowe... | Trying to change a linked model | references/transactions.md (card 2) | From docs |
| Can't edit the element until "Ajay" resaves the element to central and relinquishes it ... | Element owned by someone else, or changed in central | references/worksharing.md (card 5) | From docs |
| \Build\Debug\MyTool.dll" does not exist. | The .addin file points to a DLL that is not there | references/versions.md (card 7) | From forum |
| External Tools - External Tool Failure. Revit cannot run the external application "MyTo... | Revit could not start the add-in's application class | references/architecture.md (A2) | From docs |
| Could not load file or assembly 'Newtonsoft.Json, Version=13.0.0.0, Culture=neutral'. T... | A DLL your add-in needs could not be loaded | references/versions.md (card 7) | From forum |
| Could not load file or assembly 'System.Windows.Forms.DataVisualization'. Reference ass... | A .NET Framework-only library referenced from a .NET 8 build | references/versions.md (card 7) | From forum |
| External Tools - Wrong Full Class Name. Revit cannot run the external command "MyCommand". | The .addin names a class that is not in the DLL | references/versions.md (card 7) | From forum |
| 'DisplayUnitType' is inaccessible due to its protection level | Old units API (DisplayUnitType, UnitType, ParameterType) after upgrading | references/units.md (card 3) | From forum |
| 'ElementId' object has no attribute 'IntegerValue' | ElementId.IntegerValue after Revit 2024 | references/version-matrix.md | From docs |
| expected ElementId, got int | A number passed where Revit expects an ElementId | references/pyrevit.md (card 8) | From forum |
| (<class 'StairsPath'>, <class 'ElementId'>) | IronPython could not choose a .NET method overload | references/pyrevit.md (card 8) | From forum |
| unexpected token 'f"Changed {count} doors"' | Python 3 syntax in an IronPython 2.7 script | references/pyrevit.md (card 8) | From forum |
| Cannot import name RoomFilter | A Revit class imported from the wrong namespace | references/pyrevit.md (card 8) | From forum |
| 'NoneType' object has no attribute 'Set' | A parameter was not found (LookupParameter returned nothing) | references/transactions.md (card 2, result report) | From docs |
| Autodesk.Revit.Exceptions.OperationCanceledException | The user pressed Esc while the tool was waiting for a pick | references/picking.md (card 9) | From docs |
| 'OperationCanceledException' is an ambiguous reference between 'Autodesk.Revit.Exceptio... | Two different OperationCanceledException types are in scope (C# build error) | references/picking.md (card 9) | From docs |
| 'TextBox' is an ambiguous reference between 'System.Windows.Controls.TextBox' and 'Auto... | A WPF class and a Revit class have the same name (C# build error) | references/debugging.md | Reproduced in a build |
| Found conflicts between different versions of "System.Drawing" that could not be resolved. | Build warning about conflicting versions of System.Drawing or Microsoft.VisualBasic | references/debugging.md | Reproduced in a build |
| The collector does not have a filter applied. Extraction or iteration of elements is no... | A FilteredElementCollector was read before any filter was applied | references/speed.md (card 10) | From docs |
| ordinal not in range(128) | Text with accents or non-Latin letters written to a file opened the Python 2 way | references/data-exchange.md | Ran in IronPython 2.7.12 |
| Unable to translate bytes [FC] at index 3 from specified code page to Unicode. | json.dumps or json.dump fails on text with accents or non-Latin letters | references/pyrevit.md (card 8) | Ran in IronPython 2.7.12 |
| Autodesk.Revit.Exceptions.ArgumentException: The symbol is not active. Parameter name: ... | Family type placed before it was activated | references/families.md (card 12) | From docs |
| The document is currently modifiable! Close the transaction before calling EditFamily. | EditFamily called while a transaction is open | references/families.md (card 12) | From docs |
| Modifying  is forbidden because the document has no open transaction. (IFC export) | IFC export without an open transaction | references/ifc-export.md (card 14) | From docs |
| A dockable pane with identifier 6f1c2a4e-3b7d-4c55-9a0e-2d8b7f41c9a3 has already been r... | Docked panel registered twice | references/docked-panels.md (card 15) | From docs |
| Autodesk.Revit.Exceptions.ArgumentException: The requested dockable pane has not been c... | Docked panel asked for with no model open | references/docked-panels.md (card 15) | From forum |

## Transaction started outside the Revit API context (`outside-api-context`)

- **Where:** C# or pyRevit, usually a modeless window, a timer, async code or a thread
- **Cause:** Revit code ran from a button click in a window that stays open, a timer, a Task or async/await. Revit only accepts API calls during a command, an external event or a Revit event.
- **Fix:** Move the Revit work into an IExternalEventHandler and call ExternalEvent.Raise() from the button. Do not await anything between Raise and the work.
- **Card:** references/threading.md (card 1)
- **Check in Revit:** Click Apply twice in a row: each click changes the model once and adds one Undo entry. Switch to another project and click Apply: the tool refuses and changes nothing, as card 1 requires.
- **Source:** https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/f265a2c9-8540-9c97-9b37-4f7442becac2.htm (From docs)

## Model changed without an open transaction (`modify-outside-transaction`)

- **Where:** C# or pyRevit
- **Cause:** A call that changes the model ran with no transaction open on that document. Common cases: the write is above t.Start() or below t.Commit(), or the transaction was opened on a different document (for example the active project) than the one being changed (a new or linked document).
- **Fix:** Open one transaction on the document you change, put every write between Start() and Commit(), and check Commit() returns Committed. Some calls that look read-only also write; wrap them too.
- **Card:** references/transactions.md (card 2)
- **Check in Revit:** Run the command, then open the Undo list: one entry with the command's name.
- **Source:** https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/8f025460-c283-ea99-aa8a-5a36e11528f4.htm (From docs)

## A second transaction was started while one is open (`transaction-not-permitted`)

- **Where:** C# or pyRevit
- **Cause:** A Transaction was started inside another open Transaction (nesting is not allowed), or while Revit is handling failures, or in a read-only state. In pyRevit this often happens when a helper opens its own transaction and is called from inside another.
- **Fix:** Open one Transaction per user action. Inside it use SubTransaction for steps; to merge several transactions into one Undo entry use a TransactionGroup and Assimilate().
- **Card:** references/transactions.md (card 2)
- **Check in Revit:** Run the command; it finishes with one Undo entry and no exception.
- **Source:** https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/1146fa87-127d-c432-0f51-79a5eb102031.htm (From docs)

## Commit or RollBack called on a transaction that is not running (`commit-not-started`)

- **Where:** C# or pyRevit
- **Cause:** Commit() or RollBack() ran twice, or after Start() failed, or in a finally block after the transaction had already ended.
- **Fix:** Guard with `if t.HasStarted() and not t.HasEnded()` before RollBack(), and commit exactly once.
- **Card:** references/transactions.md (card 2)
- **Check in Revit:** Force an error inside the transaction (for example a bad parameter name); the tool reports it and the model is unchanged.
- **Source:** https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/32714010-7138-f64f-8fde-a310354448e3.htm (From docs)

## Transaction used while Revit is still handling warnings or errors (`failure-mode`)

- **Where:** C# or pyRevit, usually inside a failure preprocessor or right after Commit returned Pending
- **Cause:** Commit() returned Pending because Revit is still showing or processing a warning or error, and the code tried to start, commit or roll back another transaction before that finished.
- **Fix:** Handle warnings in an IFailuresPreprocessor set on the transaction's FailureHandlingOptions, and treat any Commit() result other than Committed as 'not kept'. Do not start a transaction from inside failure handling.
- **Card:** references/failures.md (card 4)
- **Check in Revit:** Run on elements that raise a warning (for example duplicate Mark values); the tool finishes and reports the warnings.
- **Source:** https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/32714010-7138-f64f-8fde-a310354448e3.htm (From docs)

## Using an element that no longer exists (`invalid-object`)

- **Where:** C# or pyRevit, often in modeless windows, caches or after Undo
- **Cause:** The code kept an Element (or other Revit object) between user actions. The element was deleted, its creation was undone or rolled back, or the user switched or closed the project.
- **Fix:** Store ElementId, not Element, and fetch the element again with doc.GetElement(id) each run. Check IsValidObject before using anything kept from an earlier run.
- **Card:** references/architecture.md (A3); SKILL.md rule 8
- **Check in Revit:** Run the tool, press Ctrl+Z, run it again; and run it in a second open project. No error either time.
- **Source:** https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/8092dec2-113a-0823-1a09-a46c11f99fea.htm (From docs)

## Model changed from inside a Revit event that does not allow changes (`modification-forbidden`)

- **Where:** C# or pyRevit event handlers (DocumentChanged, DocumentSaving, ViewActivated and others)
- **Cause:** Some events are read-only. DocumentChanged in particular is raised after a transaction is committed, undone or redone, and the document cannot be changed inside it.
- **Fix:** Record what changed in the handler, then do the change later: raise an ExternalEvent, use the Idling event once, or use an IUpdater (Dynamic Model Update) if the change must happen in the same transaction.
- **Card:** references/architecture.md (events); references/threading.md (card 1)
- **Check in Revit:** Trigger the event (edit an element); the follow-up change appears as its own Undo entry or inside the user's, with no error.
- **Source:** https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/53205486-5917-7c33-8e67-e362106ddc97.htm (From docs)

## Write attempted from a read-only command or while changes are disabled (`read-only-command`)

- **Where:** C# commands
- **Cause:** The command class is marked [Transaction(TransactionMode.ReadOnly)], or the document is read-only or temporarily locked by another command or event.
- **Fix:** Use [Transaction(TransactionMode.Manual)] for any command that writes, and open the transaction yourself. Check the user can edit the model by hand.
- **Card:** references/transactions.md (card 2); references/versions.md
- **Check in Revit:** Run the command on an editable model; it changes the model with one Undo entry.
- **Source:** https://forums.autodesk.com/t5/revit-api-forum/external-command-document-are-temporary-disabled/m-p/9072322 (From forum)

## Trying to change a linked model (`linked-document`)

- **Where:** C# or pyRevit tools that read elements from links
- **Cause:** Elements from a Revit link belong to the linked document, which cannot be changed from the host model.
- **Fix:** Read from the link, write only to the host document. To change the linked model, open it as its own project.
- **Card:** references/transactions.md (card 2)
- **Check in Revit:** Run on a selection that includes linked elements; they are reported as skipped, not changed.
- **Source:** https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/308ebf8d-d96d-4643-cd1d-34fffcea53fd.htm (From docs)

## Element owned by someone else, or changed in central (`worksharing-cant-edit`)

- **Where:** Any tool that writes in a workshared model; also appears without any add-in
- **Cause:** Another user owns the element or its workset, or the element was changed in central and your local copy is out of date. A tool that writes to many elements hits this on the first one it cannot borrow, and the whole change can be rolled back.
- **Fix:** Before writing, skip elements where WorksharingUtils.GetCheckoutStatus is OwnedByOtherUser or GetModelUpdatesStatus is UpdatedInCentral/DeletedInCentral, and list them in the result with the owner's name. Note: Autodesk documents a 2024.3 issue that raises this message while syncing; check the support article before blaming the tool.
- **Card:** references/worksharing.md (card 5)
- **Check in Revit:** Two sessions on one central model: user B owns one element, user A runs the tool. A's result lists that element as skipped with B's name; the rest change.
- **Source:** https://help.autodesk.com/cloudhelp/2022/ENU/Revit-Collaborate/files/GUID-27E3B22D-79D3-44F5-A630-6E5F614585B4.htm ; 2024.3 issue: https://autodesk.com/support/technical/article/caas/sfdcarticles/sfdcarticles/After-upgrading-the-Revit-to-2024-3-users-are-getting-error-to-relinquish-while-syncing.html (From docs)

## The .addin file points to a DLL that is not there (`addin-not-found`)

- **Where:** Revit start-up, C# add-ins
- **Cause:** The <Assembly> path in the .addin manifest is wrong (relative path, moved build folder, a Debug path on someone else's machine), or the DLL was not copied.
- **Fix:** Put the DLL in a folder next to the manifest and use that path; for per-year builds give each year its own folder. Check the manifest folder is the one that Revit year reads.
- **Card:** references/versions.md (card 7)
- **Check in Revit:** Start Revit with the add-in; no External Tools message, and the ribbon button appears.
- **Source:** https://forums.autodesk.com/t5/revit-architecture-forum/external-tools-add-in-assembly-not-found/m-p/12726846 (From forum)

## Revit could not start the add-in's application class (`external-tool-failure`)

- **Where:** Revit start-up, C# add-ins (IExternalApplication)
- **Cause:** OnStartup threw an exception: a missing dependency, a file or network call at start-up, an add-in built for another Revit year or .NET version, or a conflict with another add-in.
- **Fix:** Keep OnStartup to creating the ribbon; load everything else on first use, inside try/catch with a log. Build per Revit year (net48 for 2021-2024, net8.0-windows for 2025-2027).
- **Card:** references/architecture.md (A2); references/versions.md (card 7)
- **Check in Revit:** Start Revit with no other add-ins and then with your usual set; no External Tool Failure either time.
- **Source:** https://autodesk.com/support/technical/article/caas/sfdcarticles/sfdcarticles/Revit-cannot-run-the-external-application.html (From docs)

## A DLL your add-in needs could not be loaded (`could-not-load-assembly`)

- **Where:** C# add-ins, mostly after moving to Revit 2025 or adding a NuGet package
- **Cause:** Revit loads each DLL once. If Revit or another add-in already loaded a different version of the same library, yours cannot load. Or the add-in was built for .NET Framework 4.8 and runs in Revit 2025 or later, which needs .NET 8. Or the dependency was not copied next to your DLL.
- **Fix:** Build 2025 and later for net8.0-windows. Match library versions to the ones Revit ships, or rename them (ILRepack/merge). From Revit 2026 the manifest can isolate dependencies; see the versions card.
- **Card:** references/versions.md (card 7)
- **Check in Revit:** Start Revit with the add-in alongside your office's usual add-ins; the command that uses the library runs.
- **Source:** https://raw.githubusercontent.com/jeremytammik/tbc/gh-pages/a/doc/migrating_to_net_core_8.html ; https://forums.autodesk.com/t5/revit-api-forum/revit-2025-api/m-p/12881426 (From forum)

## A .NET Framework-only library referenced from a .NET 8 build (`reference-assemblies`)

- **Where:** C# add-ins for Revit 2025 and later
- **Cause:** The project references an assembly that only exists as a reference stub in .NET 8 (for example System.Windows.Forms.DataVisualization), so it compiles but cannot run.
- **Fix:** Replace the library with one that supports .NET 8, or keep that feature in the 2021-2024 build only.
- **Card:** references/versions.md (card 7)
- **Check in Revit:** Run the command that uses the library in Revit 2025 or later.
- **Source:** https://forums.autodesk.com/t5/revit-api-forum/revit-2025-plugin-using-system-windows-forms-datavisualization/m-p/12888181 (From forum)

## The .addin names a class that is not in the DLL (`wrong-class-name`)

- **Where:** C# add-ins, when a command or application is started
- **Cause:** <FullClassName> in the manifest does not match namespace.ClassName in the code exactly, or the DLL at <Assembly> is an older build without that class.
- **Fix:** Copy the namespace and class name from the code into <FullClassName> (case-sensitive) and rebuild.
- **Card:** references/versions.md (card 7)
- **Check in Revit:** Click the command; it runs.
- **Source:** https://forums.autodesk.com/t5/revit-api-forum/revit-add-in-error-wrong-full-class-name/m-p/12521405 (From forum)

## Old units API (DisplayUnitType, UnitType, ParameterType) after upgrading (`units-api-removed`)

- **Where:** C# or pyRevit code written for Revit 2021 or earlier
- **Cause:** Revit 2021 replaced DisplayUnitType, UnitType and ParameterType with ForgeTypeId (UnitTypeId, SpecTypeId, SymbolTypeId); later versions removed the old enums.
- **Fix:** Use UnitTypeId / SpecTypeId and UnitUtils.ConvertToInternalUnits(value, unitTypeId). Better: let Revit format and parse with UnitFormatUtils, as card 3 does.
- **Card:** references/units.md (card 3); references/version-matrix.md
- **Check in Revit:** Run card 3's Verify step in a metric and an imperial project.
- **Source:** https://forums.autodesk.com/t5/revit-api-forum/displayunittype-in-revit-2022/m-p/10320697 (From forum)

## ElementId.IntegerValue after Revit 2024 (`elementid-integervalue`)

- **Where:** C# or pyRevit code written for Revit 2023 or earlier
- **Cause:** From Revit 2024 element ids are 64-bit. IntegerValue is deprecated in 2024 (it fails for large ids) and removed in 2026, together with the int constructor.
- **Fix:** Use ElementId.Value (2024+) through one helper that picks the right member per year, such as dbcompat.id_value in the pyRevit starter.
- **Card:** references/version-matrix.md; references/versions.md (card 7)
- **Check in Revit:** Run the tool in Revit 2024 or later on a model with elements; ids print correctly.
- **Source:** https://raw.githubusercontent.com/jeremytammik/tbc/gh-pages/a/1989_whats_new_2024.html (From docs)

## A number passed where Revit expects an ElementId (`expected-elementid`)

- **Where:** pyRevit / IronPython
- **Cause:** A plain number (or a string) was passed to a Revit method that takes an ElementId.
- **Fix:** Pass element.Id, or build one with DB.ElementId(...) using the 64-bit value in Revit 2024 and later.
- **Card:** references/pyrevit.md (card 8); references/version-matrix.md
- **Check in Revit:** Run the button; no TypeError.
- **Source:** https://kiwix.lema.org/stackoverflow.com_en_all_2023-11/questions/74008443/revit-api-add-insulation-error-expected-elementid-got-int (From forum)

## IronPython could not choose a .NET method overload (`no-method-matches`)

- **Where:** pyRevit / IronPython, Dynamo Python
- **Cause:** The argument types do not match any overload exactly (a Python list where a .NET List[ElementId] is needed, an int where a double or ElementId is needed), or several overloads match.
- **Fix:** Convert to the exact .NET type: a List[DB.ElementId] built from the ids, float(value), a DB.ElementId. For out parameters use clr.Reference[T]() as dbcompat.parse_length does.
- **Card:** references/pyrevit.md (card 8)
- **Check in Revit:** Run the button; no TypeError.
- **Source:** https://forums.autodesk.com/t5/revit-api-forum/changetypeid-not-working-for-stairspaths-in-revit-2022/m-p/11658859 (From forum)

## Python 3 syntax in an IronPython 2.7 script (`ironpython-fstring`)

- **Where:** pyRevit (default IronPython 2.7 engine)
- **Cause:** IronPython reports the line, not the cause, so this match needs the code line from the error. f-strings, print(..., end=), type hints and other Python 3 syntax do not exist in IronPython 2.7, which is pyRevit's default engine.
- **Fix:** Use '{}'.format(x) instead of f-strings and keep to Python 2.7 syntax, or move the button to the CPython engine (#! python3) and accept its limits.
- **Card:** references/pyrevit.md (card 8)
- **Check in Revit:** Click the button; it starts. Run db_check.py on the script; no ironpython-syntax error.
- **Source:** https://discourse.mcneel.com/t/attaching-python-script-to-icon-ascii-syntax-issues/205721 (From forum)

## A Revit class imported from the wrong namespace (`import-sub-namespace`)

- **Where:** pyRevit / IronPython, Dynamo Python
- **Cause:** Some classes live in sub-namespaces: Room, RoomFilter, RoomTag in Autodesk.Revit.DB.Architecture; Space in Autodesk.Revit.DB.Mechanical; Area classes in Autodesk.Revit.DB. The class may also not exist in this Revit year.
- **Fix:** Import from the right namespace, for example `from Autodesk.Revit.DB.Architecture import RoomFilter`, and confirm the class exists in your Revit year's API reference.
- **Card:** references/pyrevit.md (card 8); references/version-matrix.md
- **Check in Revit:** Click the button; it starts without ImportError.
- **Source:** https://forums.autodesk.com/t5/revit-api-forum/copy-information-from-a-specific-parameter-to-a-room/m-p/13266152 (From forum)

## A parameter was not found (LookupParameter returned nothing) (`lookup-parameter-none`)

- **Where:** pyRevit or C#, right after LookupParameter / get_Parameter
- **Cause:** The parameter name does not exist on that element: a typo, a different Revit language, a type parameter looked up on an instance (or the reverse), or an element of another category in the selection.
- **Fix:** Check for None/null and report the element as skipped with the reason. Prefer BuiltInParameter for Revit's own parameters, which does not depend on the UI language.
- **Card:** references/transactions.md (card 2, result report); assets/pyrevit/write_script.py
- **Check in Revit:** Run on a selection that includes one element without the parameter; it is listed as skipped.
- **Source:** https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/4400b9f8-3787-0947-5113-2522ff5e5de2.htm (From docs)

## The user pressed Esc while the tool was waiting for a pick (`pick-cancelled`)

- **Where:** C#, pyRevit or Dynamo, at PickObject, PickObjects, PickPoint, PickBox or PickElementsByRectangle
- **Cause:** Not a fault in Revit. Every pick method throws this exception when the user presses Esc or right-clicks Cancel, which is the normal way to back out. The tool did not catch it, so the user sees an error for doing nothing wrong.
- **Fix:** Catch Autodesk.Revit.Exceptions.OperationCanceledException around the pick and stop quietly: return Result.Cancelled in C#, script.exit() in pyRevit. Or use pyRevit's revit.pick_element(), which returns None on Esc. Pick before the transaction starts.
- **Card:** references/picking.md (card 9)
- **Check in Revit:** Run the tool and press Esc at the pick prompt: no error window, nothing in the Undo list, nothing changed.
- **Source:** https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/0315fd62-b533-1817-2f2d-d9ebd4bc8e33.htm (From docs)

## Two different OperationCanceledException types are in scope (C# build error) (`cancel-type-ambiguous`)

- **Where:** C# build, in a file with both using System; and using Autodesk.Revit.Exceptions;
- **Cause:** .NET has System.OperationCanceledException and Revit has its own Autodesk.Revit.Exceptions.OperationCanceledException. They are unrelated classes; a cancelled pick throws Revit's. With both namespaces imported the short name is ambiguous. With only using System; the code compiles but catches the wrong one and Esc still ends in an error.
- **Fix:** Write the Revit type in full: catch (Autodesk.Revit.Exceptions.OperationCanceledException). Do not fix the build error by deleting the Revit using and keeping the short name.
- **Card:** references/picking.md (card 9)
- **Check in Revit:** Build succeeds. In Revit, press Esc at the pick prompt: the command ends with no error dialog.
- **Source:** https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/aea34480-ceb5-b49f-129d-0799e7bb1c21.htm (From docs)

## A WPF class and a Revit class have the same name (C# build error) (`ambiguous-wpf-revit`)

- **Where:** C# build, in a file that uses both WPF (a window) and the Revit API
- **Cause:** Both libraries have a class called TextBox (seen in this project's build), and the same happens with other shared names such as Line, Grid or Point. With both namespaces imported the short name could mean either, and the compiler refuses to guess.
- **Fix:** At the top of that file say which one you mean, for example using TextBox = System.Windows.Controls.TextBox; or write the full name where it is used. Do not remove a using to make the error go away; other lines need it.
- **Card:** references/debugging.md
- **Check in Revit:** The build succeeds, and the window still shows the control.
- **Source:** https://github.com/AjayVardhu/db-addin-builder/blob/main/TESTING.md (Reproduced in a build)

## Build warning about conflicting versions of System.Drawing or Microsoft.VisualBasic (`msb3277-revit-desktop`)

- **Where:** C# build for Revit 2025 or later (.NET 8 or 10), with RevitAPI.dll referenced from the Revit folder
- **Cause:** Revit's API files use Windows Forms as well as WPF. A project that turns on only WPF gets an older stand-in for those two libraries, and the build reports the mismatch.
- **Fix:** Add <UseWindowsForms>true</UseWindowsForms> beside <UseWPF>true</UseWPF> in the project file. The starter project has it.
- **Card:** references/debugging.md
- **Check in Revit:** The build for that year finishes with 0 warnings.
- **Source:** https://github.com/AjayVardhu/db-addin-builder/blob/main/TESTING.md (Reproduced in a build)

## A FilteredElementCollector was read before any filter was applied (`collector-no-filter`)

- **Where:** C#, pyRevit or Dynamo, at ToElements, ToElementIds, FirstElement or a loop over the collector
- **Cause:** FilteredElementCollector(doc) alone is not allowed to return anything. Revit requires at least one filter before elements are read.
- **Fix:** Say what you want: OfCategory(BuiltInCategory.OST_Doors) or OfClass(typeof(Wall)), plus WhereElementIsNotElementType() for placed elements. Avoid asking for every element in the model; it is the slowest query there is.
- **Card:** references/speed.md (card 10)
- **Check in Revit:** Run the tool: no exception, and the count it reports matches a schedule of the same category.
- **Source:** https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/732b4a0d-62d8-b86d-120b-8ea3d9713b34.htm (From docs)

## Text with accents or non-Latin letters written to a file opened the Python 2 way (`csv-ascii-encode`)

- **Where:** pyRevit with the default IronPython 2.7 engine, writing a CSV or text file
- **Cause:** The file was opened with plain open(path, 'w') or 'wb'. That file accepts only ASCII, so the first element name, Mark or Comment with an accent, a degree sign or non-Latin text stops the export part way through.
- **Fix:** Open the file with an encoding: codecs.open(path, 'w', encoding='utf-8-sig'), which Excel also reads correctly, or use the starter's lib/dbcsv.py (write_csv, read_csv).
- **Card:** references/data-exchange.md
- **Check in Revit:** Put an accented letter in one element's Comments, export, and open the file in Excel: the letter shows correctly and every row is there.
- **Source:** https://docs.python.org/2.7/library/codecs.html#codecs.open (Ran in IronPython 2.7.12)

## json.dumps or json.dump fails on text with accents or non-Latin letters (`json-dumps-non-ascii`)

- **Where:** pyRevit with the default IronPython 2.7 engine, saving settings or data as JSON
- **Cause:** In IronPython 2.7.12 json.dumps and json.dump fail when the data holds a letter outside ASCII. An accented Latin letter gives "'unknown' codec can't decode byte"; a Chinese character gives "'ascii' codec can't encode character", raised inside json. It takes only an accented family, view, sheet or user name, a degree sign, non-Latin text. The same script works on a model whose names are plain English, so the fault appears late, on a real project.
- **Fix:** Write the JSON text with dbui.to_json(value) from the starter's lib/dbui.py and save it with io.open(path, 'w', encoding='utf-8'). Reading is not affected: json.load and json.loads work. The safety check reports this as py2-json-dumps.
- **Card:** references/pyrevit.md (card 8)
- **Check in Revit:** Put an accented letter in a value the tool saves (a view name such as 'Geprüft'), run the tool twice: the second run reads the saved value back unchanged.
- **Source:** https://github.com/AjayVardhu/db-addin-builder/blob/main/tests/ipy_dbui.py (Ran in IronPython 2.7.12)

## Family type placed before it was activated (`symbol-not-active`)

- **Where:** C# or pyRevit, NewFamilyInstance
- **Cause:** A family type that no instance in the model uses is inactive until something activates it, and NewFamilyInstance refuses an inactive type.
- **Fix:** Inside the transaction, before placing: if not symbol.IsActive, call symbol.Activate() and doc.Regenerate().
- **Card:** references/families.md (card 12)
- **Check in Revit:** Delete every instance of a door type, then run the tool with that type: it places the door, and one Ctrl+Z removes it.
- **Source:** https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/4a037d33-8251-2a50-5470-c98320e2faff.htm (From docs)

## EditFamily called while a transaction is open (`editfamily-in-transaction`)

- **Where:** C# or pyRevit, editing a loaded family
- **Cause:** doc.EditFamily (and reloading the family into the project) needs the project to have no open transaction. The command's transaction was still open.
- **Fix:** Commit or roll back the project's transaction first. Edit the family in its own transaction on the family document, close it, then load it back with an IFamilyLoadOptions.
- **Card:** references/families.md (card 12)
- **Check in Revit:** Run the edit-and-reload on a family: no family document is left open, and the project gets one Undo entry.
- **Source:** https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/56e636ee-5008-0ee5-9d6c-5f622dedfbcb.htm (From docs)

## IFC export without an open transaction (`ifc-export-no-transaction`)

- **Where:** C# or pyRevit, Document.Export with IFCExportOptions
- **Cause:** IFC export may change the document while it works, so Revit requires an open transaction, even though PDF and DWG export do not.
- **Fix:** Start a transaction, call doc.Export(folder, name, options), then roll the transaction back so the model is unchanged and nothing lands in the Undo list.
- **Card:** references/ifc-export.md (card 14)
- **Check in Revit:** Export a 3D view: the .ifc file is written, and the Undo list has no Export IFC entry.
- **Source:** https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/7efa4eb3-8d94-b8e7-f608-3dbae751331d.htm (From docs)

## Docked panel registered twice (`dockable-pane-registered`)

- **Where:** C# add-in or pyRevit startup.py
- **Cause:** Revit accepts one registration per panel id per session. The registration ran a second time: from a ribbon command clicked again, or from pyRevit's startup.py after a reload.
- **Fix:** Register once at start-up: C# in IExternalApplication.OnStartup; pyRevit only when forms.is_registered_dockable_panel(PanelType) is False. Keep one fixed GUID per panel.
- **Card:** references/docked-panels.md (card 15)
- **Check in Revit:** Reload pyRevit (or restart Revit for C#): no error, and the panel opens where the user left it.
- **Source:** https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/3c913e04-4444-319e-04bb-61a4784b5d4d.htm (From docs)

## Docked panel asked for with no model open (`dockable-pane-not-created`)

- **Where:** C# or pyRevit, GetDockablePane or open_dockable_panel
- **Cause:** Revit creates add-in panels only when a model is open. With no model open, the panel does not exist yet, even though it is registered.
- **Fix:** Show the panel only from a ribbon button (available only with a model open), and catch the error with a message: "Open a project first."
- **Card:** references/docked-panels.md (card 15)
- **Check in Revit:** Close every model and click the panel button: a plain message, no error window.
- **Source:** https://forums.autodesk.com/t5/revit-api-forum/getdockablepane-throws-exception-when-no-document-open/m-p/9058347 (From forum)

Not listed? Ask for the full error text, Revit year and build, pyRevit version and engine, and what was selected; then match the symptom to a card.
