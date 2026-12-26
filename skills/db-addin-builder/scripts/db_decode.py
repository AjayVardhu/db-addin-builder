#!/usr/bin/env python3
# db-check: skip-file -- a Python 3 tool of this skill, not Revit code
"""db.Addin Builder error decoder.

Paste the exact error text from Revit, pyRevit, Visual Studio or the build log.
It prints the likely cause, the fix, the rule card to read and a source.

    python scripts/db_decode.py error.txt
    python scripts/db_decode.py -            (then paste, end with Ctrl+Z Enter / Ctrl+D)
    python scripts/db_decode.py --md > references/errors.md

Every entry quotes a source. Evidence levels:
  From docs   - the message or behaviour is in Autodesk or pyRevit documentation or source.
  From forum  - seen in the Revit API forum or similar with an accepted answer; not in official docs.
  Ran in Revit <year> - reproduced in that Revit year by this project (see TESTING.md).
  Ran in IronPython 2.7.12 - reproduced by this project in pyRevit's default engine, outside Revit.
  Reproduced in a build - a compiler error this project got from a real build against the Revit API.
"""
from __future__ import print_function

import argparse
import io
import os
import re
import sys

# Each entry: id, title, patterns (case-insensitive regex; more matches rank higher), where,
# cause, fix, card, check, source, evidence, sample (a real-looking message used by the tests).
ERRORS = [
    {
        "id": "outside-api-context",
        "title": "Transaction started outside the Revit API context",
        "patterns": [r"outside of api context", r"outside of revit api context",
                     r"running outside of api context is not allowed"],
        "where": "C# or pyRevit, usually a modeless window, a timer, async code or a thread",
        "cause": "Revit code ran from a button click in a window that stays open, a timer, a Task or async/await. "
                 "Revit only accepts API calls during a command, an external event or a Revit event.",
        "fix": "Move the Revit work into an IExternalEventHandler and call ExternalEvent.Raise() from the button. "
               "Do not await anything between Raise and the work.",
        "card": "references/threading.md (card 1)",
        "check": "Click Apply twice in a row: each click changes the model once and adds one Undo entry. Switch to another "
                 "project and click Apply: the tool refuses and changes nothing, as card 1 requires.",
        "source": "https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/f265a2c9-8540-9c97-9b37-4f7442becac2.htm",
        "evidence": "From docs",
        "sample": "Autodesk.Revit.Exceptions.InvalidOperationException: Starting a transaction from an external "
                  "application running outside of API context is not allowed.",
    },
    {
        "id": "modify-outside-transaction",
        "title": "Model changed without an open transaction",
        "patterns": [r"modify the model outside of transaction", r"ModificationOutsideTransactionException"],
        "where": "C# or pyRevit",
        "cause": "A call that changes the model ran with no transaction open on that document. Common cases: the "
                 "write is above t.Start() or below t.Commit(), or the transaction was opened on a different document "
                 "(for example the active project) than the one being changed (a new or linked document).",
        "fix": "Open one transaction on the document you change, put every write between Start() and Commit(), and "
               "check Commit() returns Committed. Some calls that look read-only also write; wrap them too.",
        "card": "references/transactions.md (card 2)",
        "check": "Run the command, then open the Undo list: one entry with the command's name.",
        "source": "https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/8f025460-c283-ea99-aa8a-5a36e11528f4.htm",
        "evidence": "From docs",
        "sample": "Autodesk.Revit.Exceptions.ModificationOutsideTransactionException: Attempt to modify the model "
                  "outside of transaction.",
    },
    {
        "id": "transaction-not-permitted",
        "title": "A second transaction was started while one is open",
        "patterns": [r"starting a new transaction is not permitted",
                     r"transaction started already and has not been completed"],
        "where": "C# or pyRevit",
        "cause": "A Transaction was started inside another open Transaction (nesting is not allowed), or while Revit "
                 "is handling failures, or in a read-only state. In pyRevit this often happens when a helper opens its "
                 "own transaction and is called from inside another.",
        "fix": "Open one Transaction per user action. Inside it use SubTransaction for steps; to merge several "
               "transactions into one Undo entry use a TransactionGroup and Assimilate().",
        "card": "references/transactions.md (card 2)",
        "check": "Run the command; it finishes with one Undo entry and no exception.",
        "source": "https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/1146fa87-127d-c432-0f51-79a5eb102031.htm",
        "evidence": "From docs",
        "sample": "Autodesk.Revit.Exceptions.InvalidOperationException: Starting a new transaction is not permitted. "
                  "It could be because another transaction already started and has not been completed yet.",
    },
    {
        "id": "commit-not-started",
        "title": "Commit or RollBack called on a transaction that is not running",
        "patterns": [r"status of the transaction is not .?started", r"must be started before calling commit"],
        "where": "C# or pyRevit",
        "cause": "Commit() or RollBack() ran twice, or after Start() failed, or in a finally block after the "
                 "transaction had already ended.",
        "fix": "Guard with `if t.HasStarted() and not t.HasEnded()` before RollBack(), and commit exactly once.",
        "card": "references/transactions.md (card 2)",
        "check": "Force an error inside the transaction (for example a bad parameter name); the tool reports it and "
                 "the model is unchanged.",
        "source": "https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/32714010-7138-f64f-8fde-a310354448e3.htm",
        "evidence": "From docs",
        "sample": "InvalidOperationException: The current status of the transaction is not 'Started'. Transaction "
                  "must be started before calling Commit or Rollback.",
    },
    {
        "id": "failure-mode",
        "title": "Transaction used while Revit is still handling warnings or errors",
        "patterns": [r"currently in failure mode", r"until failure handling is finished"],
        "where": "C# or pyRevit, usually inside a failure preprocessor or right after Commit returned Pending",
        "cause": "Commit() returned Pending because Revit is still showing or processing a warning or error, and the "
                 "code tried to start, commit or roll back another transaction before that finished.",
        "fix": "Handle warnings in an IFailuresPreprocessor set on the transaction's FailureHandlingOptions, and treat "
               "any Commit() result other than Committed as 'not kept'. Do not start a transaction from inside failure "
               "handling.",
        "card": "references/failures.md (card 4)",
        "check": "Run on elements that raise a warning (for example duplicate Mark values); the tool finishes and "
                 "reports the warnings.",
        "source": "https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/32714010-7138-f64f-8fde-a310354448e3.htm",
        "evidence": "From docs",
        "sample": "The transaction's document is currently in failure mode. No transaction operations are permitted "
                  "until failure handling is finished.",
    },
    {
        "id": "invalid-object",
        "title": "Using an element that no longer exists",
        "patterns": [r"referenced object is not valid", r"InvalidObjectException", r"managed object is not valid"],
        "where": "C# or pyRevit, often in modeless windows, caches or after Undo",
        "cause": "The code kept an Element (or other Revit object) between user actions. The element was deleted, its "
                 "creation was undone or rolled back, or the user switched or closed the project.",
        "fix": "Store ElementId, not Element, and fetch the element again with doc.GetElement(id) each run. Check "
               "IsValidObject before using anything kept from an earlier run.",
        "card": "references/architecture.md (A3); SKILL.md rule 8",
        "check": "Run the tool, press Ctrl+Z, run it again; and run it in a second open project. No error either time.",
        "source": "https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/8092dec2-113a-0823-1a09-a46c11f99fea.htm",
        "evidence": "From docs",
        "sample": "Autodesk.Revit.Exceptions.InvalidObjectException: The referenced object is not valid, possibly "
                  "because it has been deleted from the database, or its creation was undone.",
    },
    {
        "id": "modification-forbidden",
        "title": "Model changed from inside a Revit event that does not allow changes",
        "patterns": [r"ModificationForbiddenException", r"modification of the document is forbidden",
                     r"illegal attempt to modify document", r"raising document change event"],
        "where": "C# or pyRevit event handlers (DocumentChanged, DocumentSaving, ViewActivated and others)",
        "cause": "Some events are read-only. DocumentChanged in particular is raised after a transaction is committed, "
                 "undone or redone, and the document cannot be changed inside it.",
        "fix": "Record what changed in the handler, then do the change later: raise an ExternalEvent, use the Idling "
               "event once, or use an IUpdater (Dynamic Model Update) if the change must happen in the same "
               "transaction.",
        "card": "references/architecture.md (events); references/threading.md (card 1)",
        "check": "Trigger the event (edit an element); the follow-up change appears as its own Undo entry or inside the "
                 "user's, with no error.",
        "source": "https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/53205486-5917-7c33-8e67-e362106ddc97.htm",
        "evidence": "From docs",
        "sample": "Autodesk.Revit.Exceptions.ModificationForbiddenException: Illegal attempt to modify document. "
                  "Reason: raising document change event.",
    },
    {
        "id": "read-only-command",
        "title": "Write attempted from a read-only command or while changes are disabled",
        "patterns": [r"read-only external command", r"changes to the document are temporarily disabled",
                     r"TransactionMode\.ReadOnly"],
        "where": "C# commands",
        "cause": "The command class is marked [Transaction(TransactionMode.ReadOnly)], or the document is read-only "
                 "or temporarily locked by another command or event.",
        "fix": "Use [Transaction(TransactionMode.Manual)] for any command that writes, and open the transaction "
               "yourself. Check the user can edit the model by hand.",
        "card": "references/transactions.md (card 2); references/versions.md",
        "check": "Run the command on an editable model; it changes the model with one Undo entry.",
        "source": "https://forums.autodesk.com/t5/revit-api-forum/external-command-document-are-temporary-disabled/m-p/9072322",
        "evidence": "From forum",
        "sample": "Cannot modify the document for either a read-only external command is being executed, or changes "
                  "to the document are temporarily disabled.",
    },
    {
        "id": "linked-document",
        "title": "Trying to change a linked model",
        "patterns": [r"linked documents? (are|is) not allowed to be modified", r"transactions in linked documents"],
        "where": "C# or pyRevit tools that read elements from links",
        "cause": "Elements from a Revit link belong to the linked document, which cannot be changed from the host "
                 "model.",
        "fix": "Read from the link, write only to the host document. To change the linked model, open it as its own "
               "project.",
        "card": "references/transactions.md (card 2)",
        "check": "Run on a selection that includes linked elements; they are reported as skipped, not changed.",
        "source": "https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/308ebf8d-d96d-4643-cd1d-34fffcea53fd.htm",
        "evidence": "From docs",
        "sample": "Transactions in linked documents are not permitted, for linked documents are not allowed to be "
                  "modified.",
    },
    {
        "id": "worksharing-cant-edit",
        "title": "Element owned by someone else, or changed in central",
        "patterns": [r"can.t edit the element until", r"relinquishes it and you reload latest",
                     r"cannot be edited.*reload latest", r"OwnedByOtherUser|UpdatedInCentral"],
        "where": "Any tool that writes in a workshared model; also appears without any add-in",
        "cause": "Another user owns the element or its workset, or the element was changed in central and your local "
                 "copy is out of date. A tool that writes to many elements hits this on the first one it cannot "
                 "borrow, and the whole change can be rolled back.",
        "fix": "Before writing, skip elements where WorksharingUtils.GetCheckoutStatus is OwnedByOtherUser or "
               "GetModelUpdatesStatus is UpdatedInCentral/DeletedInCentral, and list them in the result with the "
               "owner's name. Note: Autodesk documents a 2024.3 issue that raises this message while syncing; check "
               "the support article before blaming the tool.",
        "card": "references/worksharing.md (card 5)",
        "check": "Two sessions on one central model: user B owns one element, user A runs the tool. A's result lists "
                 "that element as skipped with B's name; the rest change.",
        "source": "https://help.autodesk.com/cloudhelp/2022/ENU/Revit-Collaborate/files/GUID-27E3B22D-79D3-44F5-A630-6E5F614585B4.htm "
                  "; 2024.3 issue: https://autodesk.com/support/technical/article/caas/sfdcarticles/sfdcarticles/After-upgrading-the-Revit-to-2024-3-users-are-getting-error-to-relinquish-while-syncing.html",
        "evidence": "From docs",
        "sample": "Can't edit the element until \"Ajay\" resaves the element to central and relinquishes it and you "
                  "Reload Latest.",
    },
    {
        "id": "addin-not-found",
        "title": "The .addin file points to a DLL that is not there",
        "patterns": [r"add-?in assembly not found", r"failed to initialize the add-?in"],
        "where": "Revit start-up, C# add-ins",
        "cause": "The <Assembly> path in the .addin manifest is wrong (relative path, moved build folder, a Debug path "
                 "on someone else's machine), or the DLL was not copied.",
        "fix": "Put the DLL in a folder next to the manifest and use that path; for per-year builds give each year "
               "its own folder. Check the manifest folder is the one that Revit year reads.",
        "card": "references/versions.md (card 7)",
        "check": "Start Revit with the add-in; no External Tools message, and the ribbon button appears.",
        "source": "https://forums.autodesk.com/t5/revit-architecture-forum/external-tools-add-in-assembly-not-found/m-p/12726846",
        "evidence": "From forum",
        "sample": "External Tools - Add-in Assembly Not Found. Failed to initialize the add-in \"MyTool\" because the "
                  "assembly \"C:\\Build\\Debug\\MyTool.dll\" does not exist.",
    },
    {
        "id": "external-tool-failure",
        "title": "Revit could not start the add-in's application class",
        "patterns": [r"revit cannot run the external application", r"external tool failure"],
        "where": "Revit start-up, C# add-ins (IExternalApplication)",
        "cause": "OnStartup threw an exception: a missing dependency, a file or network call at start-up, an add-in "
                 "built for another Revit year or .NET version, or a conflict with another add-in.",
        "fix": "Keep OnStartup to creating the ribbon; load everything else on first use, inside try/catch with a log. "
               "Build per Revit year (net48 for 2021-2024, net8.0-windows for 2025-2027).",
        "card": "references/architecture.md (A2); references/versions.md (card 7)",
        "check": "Start Revit with no other add-ins and then with your usual set; no External Tool Failure either time.",
        "source": "https://autodesk.com/support/technical/article/caas/sfdcarticles/sfdcarticles/Revit-cannot-run-the-external-application.html",
        "evidence": "From docs",
        "sample": "External Tools - External Tool Failure. Revit cannot run the external application \"MyTool\". "
                  "Contact the provider for assistance.",
    },
    {
        "id": "could-not-load-assembly",
        "title": "A DLL your add-in needs could not be loaded",
        "patterns": [r"could not load file or assembly", r"FileNotFoundException.*assembly",
                     r"FileLoadException"],
        "where": "C# add-ins, mostly after moving to Revit 2025 or adding a NuGet package",
        "cause": "Revit loads each DLL once. If Revit or another add-in already loaded a different version of the same "
                 "library, yours cannot load. Or the add-in was built for .NET Framework 4.8 and runs in Revit 2025 "
                 "or later, which needs .NET 8. Or the dependency was not copied next to your DLL.",
        "fix": "Build 2025 and later for net8.0-windows. Match library versions to the ones Revit ships, or rename "
               "them (ILRepack/merge). From Revit 2026 the manifest can isolate dependencies; see the versions card.",
        "card": "references/versions.md (card 7)",
        "check": "Start Revit with the add-in alongside your office's usual add-ins; the command that uses the library "
                 "runs.",
        "source": "https://raw.githubusercontent.com/jeremytammik/tbc/gh-pages/a/doc/migrating_to_net_core_8.html "
                  "; https://forums.autodesk.com/t5/revit-api-forum/revit-2025-api/m-p/12881426",
        "evidence": "From forum",
        "sample": "System.IO.FileNotFoundException: Could not load file or assembly 'Newtonsoft.Json, Version=13.0.0.0, "
                  "Culture=neutral'. The system cannot find the file specified.",
    },
    {
        "id": "reference-assemblies",
        "title": "A .NET Framework-only library referenced from a .NET 8 build",
        "patterns": [r"reference assemblies cannot be loaded for execution", r"BadImageFormatException"],
        "where": "C# add-ins for Revit 2025 and later",
        "cause": "The project references an assembly that only exists as a reference stub in .NET 8 (for example "
                 "System.Windows.Forms.DataVisualization), so it compiles but cannot run.",
        "fix": "Replace the library with one that supports .NET 8, or keep that feature in the 2021-2024 build only.",
        "card": "references/versions.md (card 7)",
        "check": "Run the command that uses the library in Revit 2025 or later.",
        "source": "https://forums.autodesk.com/t5/revit-api-forum/revit-2025-plugin-using-system-windows-forms-datavisualization/m-p/12888181",
        "evidence": "From forum",
        "sample": "System.BadImageFormatException: Could not load file or assembly "
                  "'System.Windows.Forms.DataVisualization'. Reference assemblies cannot be loaded for execution.",
    },
    {
        "id": "wrong-class-name",
        "title": "The .addin names a class that is not in the DLL",
        "patterns": [r"wrong full class name", r"could not load type", r"TypeLoadException"],
        "where": "C# add-ins, when a command or application is started",
        "cause": "<FullClassName> in the manifest does not match namespace.ClassName in the code exactly, or the DLL "
                 "at <Assembly> is an older build without that class.",
        "fix": "Copy the namespace and class name from the code into <FullClassName> (case-sensitive) and rebuild.",
        "card": "references/versions.md (card 7)",
        "check": "Click the command; it runs.",
        "source": "https://forums.autodesk.com/t5/revit-api-forum/revit-add-in-error-wrong-full-class-name/m-p/12521405",
        "evidence": "From forum",
        "sample": "External Tools - Wrong Full Class Name. Revit cannot run the external command \"MyCommand\".",
    },
    {
        "id": "units-api-removed",
        "title": "Old units API (DisplayUnitType, UnitType, ParameterType) after upgrading",
        "patterns": [r"DisplayUnitType", r"\bUnitType\b", r"ParameterType", r"\bDUT_[A-Z_]+", r"\bUT_[A-Z_]+"],
        "where": "C# or pyRevit code written for Revit 2021 or earlier",
        "cause": "Revit 2021 replaced DisplayUnitType, UnitType and ParameterType with ForgeTypeId (UnitTypeId, "
                 "SpecTypeId, SymbolTypeId); later versions removed the old enums.",
        "fix": "Use UnitTypeId / SpecTypeId and UnitUtils.ConvertToInternalUnits(value, unitTypeId). Better: let "
               "Revit format and parse with UnitFormatUtils, as card 3 does.",
        "card": "references/units.md (card 3); references/version-matrix.md",
        "check": "Run card 3's Verify step in a metric and an imperial project.",
        "source": "https://forums.autodesk.com/t5/revit-api-forum/displayunittype-in-revit-2022/m-p/10320697",
        "evidence": "From forum",
        "sample": "error CS0122: 'DisplayUnitType' is inaccessible due to its protection level",
    },
    {
        "id": "elementid-integervalue",
        "title": "ElementId.IntegerValue after Revit 2024",
        "patterns": [r"IntegerValue", r"ElementId\(int\)|new ElementId\(\s*\d"],
        "where": "C# or pyRevit code written for Revit 2023 or earlier",
        "cause": "From Revit 2024 element ids are 64-bit. IntegerValue is deprecated in 2024 (it fails for large ids) "
                 "and removed in 2026, together with the int constructor.",
        "fix": "Use ElementId.Value (2024+) through one helper that picks the right member per year, such as "
               "dbcompat.id_value in the pyRevit starter.",
        "card": "references/version-matrix.md; references/versions.md (card 7)",
        "check": "Run the tool in Revit 2024 or later on a model with elements; ids print correctly.",
        "source": "https://raw.githubusercontent.com/jeremytammik/tbc/gh-pages/a/1989_whats_new_2024.html",
        "evidence": "From docs",
        "sample": "AttributeError: 'ElementId' object has no attribute 'IntegerValue'",
    },
    {
        "id": "expected-elementid",
        "title": "A number passed where Revit expects an ElementId",
        "patterns": [r"expected ElementId, got (int|long|Int64)", r"expected ElementId"],
        "where": "pyRevit / IronPython",
        "cause": "A plain number (or a string) was passed to a Revit method that takes an ElementId.",
        "fix": "Pass element.Id, or build one with DB.ElementId(...) using the 64-bit value in Revit 2024 and later.",
        "card": "references/pyrevit.md (card 8); references/version-matrix.md",
        "check": "Run the button; no TypeError.",
        "source": "https://kiwix.lema.org/stackoverflow.com_en_all_2023-11/questions/74008443/revit-api-add-insulation-error-expected-elementid-got-int",
        "evidence": "From forum",
        "sample": "TypeError: expected ElementId, got int",
    },
    {
        "id": "no-method-matches",
        "title": "IronPython could not choose a .NET method overload",
        "patterns": [r"no method matches given arguments", r"multiple targets could match"],
        "where": "pyRevit / IronPython, Dynamo Python",
        "cause": "The argument types do not match any overload exactly (a Python list where a .NET List[ElementId] is "
                 "needed, an int where a double or ElementId is needed), or several overloads match.",
        "fix": "Convert to the exact .NET type: a List[DB.ElementId] built from the ids, float(value), a DB.ElementId. For out "
               "parameters use clr.Reference[T]() as dbcompat.parse_length does.",
        "card": "references/pyrevit.md (card 8)",
        "check": "Run the button; no TypeError.",
        "source": "https://forums.autodesk.com/t5/revit-api-forum/changetypeid-not-working-for-stairspaths-in-revit-2022/m-p/11658859",
        "evidence": "From forum",
        "sample": "TypeError: No method matches given arguments for ChangeTypeId: (<class 'StairsPath'>, <class "
                  "'ElementId'>)",
    },
    {
        "id": "ironpython-fstring",
        "title": "Python 3 syntax in an IronPython 2.7 script",
        "patterns": [r"syntaxerror.*\bf[\"']", r"\bf[\"'][^\"']*\{[^}]*\}[^\"']*[\"'].*syntaxerror",
                     r"unexpected token.*\bf[\"']", r"f-string"],
        "where": "pyRevit (default IronPython 2.7 engine)",
        "cause": "IronPython reports the line, not the cause, so this match needs the code line from the error. "
                 "f-strings, print(..., end=), type hints and other Python 3 syntax do not exist in IronPython 2.7, "
                 "which is pyRevit's default engine.",
        "fix": "Use '{}'.format(x) instead of f-strings and keep to Python 2.7 syntax, or move the button to the "
               "CPython engine (#! python3) and accept its limits.",
        "card": "references/pyrevit.md (card 8)",
        "check": "Click the button; it starts. Run db_check.py on the script; no ironpython-syntax error.",
        "source": "https://discourse.mcneel.com/t/attaching-python-script-to-icon-ascii-syntax-issues/205721",
        "evidence": "From forum",
        "sample": "SyntaxError: unexpected token 'f\"Changed {count} doors\"'",
    },
    {
        "id": "import-sub-namespace",
        "title": "A Revit class imported from the wrong namespace",
        "patterns": [r"cannot import name", r"no module named autodesk", r"has no attribute '(Room|Space|Area)"],
        "where": "pyRevit / IronPython, Dynamo Python",
        "cause": "Some classes live in sub-namespaces: Room, RoomFilter, RoomTag in Autodesk.Revit.DB.Architecture; "
                 "Space in Autodesk.Revit.DB.Mechanical; Area classes in Autodesk.Revit.DB. The class may also not "
                 "exist in this Revit year.",
        "fix": "Import from the right namespace, for example `from Autodesk.Revit.DB.Architecture import RoomFilter`, "
               "and confirm the class exists in your Revit year's API reference.",
        "card": "references/pyrevit.md (card 8); references/version-matrix.md",
        "check": "Click the button; it starts without ImportError.",
        "source": "https://forums.autodesk.com/t5/revit-api-forum/copy-information-from-a-specific-parameter-to-a-room/m-p/13266152",
        "evidence": "From forum",
        "sample": "ImportError: Cannot import name RoomFilter",
    },
    {
        "id": "lookup-parameter-none",
        "title": "A parameter was not found (LookupParameter returned nothing)",
        "patterns": [r"'NoneType' object has no attribute '(Set|AsString|AsDouble|AsInteger|AsValueString|AsElementId|IsReadOnly|StorageType)'",
                     r"Object reference not set to an instance of an object"],
        "where": "pyRevit or C#, right after LookupParameter / get_Parameter",
        "cause": "The parameter name does not exist on that element: a typo, a different Revit language, a type "
                 "parameter looked up on an instance (or the reverse), or an element of another category in the "
                 "selection.",
        "fix": "Check for None/null and report the element as skipped with the reason. Prefer BuiltInParameter for "
               "Revit's own parameters, which does not depend on the UI language.",
        "card": "references/transactions.md (card 2, result report); assets/pyrevit/write_script.py",
        "check": "Run on a selection that includes one element without the parameter; it is listed as skipped.",
        "source": "https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/4400b9f8-3787-0947-5113-2522ff5e5de2.htm",
        "evidence": "From docs",
        "sample": "AttributeError: 'NoneType' object has no attribute 'Set'",
    },
    {
        "id": "pick-cancelled",
        "title": "The user pressed Esc while the tool was waiting for a pick",
        "patterns": [r"Revit\.Exceptions\.OperationCanceledException", r"aborted the pick",
                     r"Pick(?:Objects?|Point|Box|ElementsByRectangle)[\s\S]{0,400}OperationCanceledException"],
        "where": "C#, pyRevit or Dynamo, at PickObject, PickObjects, PickPoint, PickBox or PickElementsByRectangle",
        "cause": "Not a fault in Revit. Every pick method throws this exception when the user presses Esc or "
                 "right-clicks Cancel, which is the normal way to back out. The tool did not catch it, so the user "
                 "sees an error for doing nothing wrong.",
        "fix": "Catch Autodesk.Revit.Exceptions.OperationCanceledException around the pick and stop quietly: return "
               "Result.Cancelled in C#, script.exit() in pyRevit. Or use pyRevit's revit.pick_element(), which "
               "returns None on Esc. Pick before the transaction starts.",
        "card": "references/picking.md (card 9)",
        "check": "Run the tool and press Esc at the pick prompt: no error window, nothing in the Undo list, nothing "
                 "changed.",
        "source": "https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/0315fd62-b533-1817-2f2d-d9ebd4bc8e33.htm",
        "evidence": "From docs",
        "sample": "Autodesk.Revit.Exceptions.OperationCanceledException",
    },
    {
        "id": "cancel-type-ambiguous",
        "title": "Two different OperationCanceledException types are in scope (C# build error)",
        "patterns": [r"OperationCanceledException' is an ambiguous reference",
                     r"ambiguous reference between[\s\S]{0,120}OperationCanceledException"],
        "where": "C# build, in a file with both using System; and using Autodesk.Revit.Exceptions;",
        "cause": ".NET has System.OperationCanceledException and Revit has its own "
                 "Autodesk.Revit.Exceptions.OperationCanceledException. They are unrelated classes; a cancelled pick "
                 "throws Revit's. With both namespaces imported the short name is ambiguous. With only using System; "
                 "the code compiles but catches the wrong one and Esc still ends in an error.",
        "fix": "Write the Revit type in full: catch (Autodesk.Revit.Exceptions.OperationCanceledException). Do not "
               "fix the build error by deleting the Revit using and keeping the short name.",
        "card": "references/picking.md (card 9)",
        "check": "Build succeeds. In Revit, press Esc at the pick prompt: the command ends with no error dialog.",
        "source": "https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/aea34480-ceb5-b49f-129d-0799e7bb1c21.htm",
        "evidence": "From docs",
        "sample": "error CS0104: 'OperationCanceledException' is an ambiguous reference between "
                  "'Autodesk.Revit.Exceptions.OperationCanceledException' and 'System.OperationCanceledException'",
    },
    {
        "id": "ambiguous-wpf-revit",
        "title": "A WPF class and a Revit class have the same name (C# build error)",
        "patterns": [r"ambiguous reference between '(?:System\.Windows|Autodesk\.Revit\.(?:UI|DB))[\w.]*' and "
                     r"'(?:System\.Windows|Autodesk\.Revit\.(?:UI|DB))"],
        "where": "C# build, in a file that uses both WPF (a window) and the Revit API",
        "cause": "Both libraries have a class called TextBox (seen in this project's build), and the same happens "
                 "with other shared names such as Line, Grid or Point. With both "
                 "namespaces imported the short name could mean either, and the compiler refuses to guess.",
        "fix": "At the top of that file say which one you mean, for example "
               "using TextBox = System.Windows.Controls.TextBox; or write the full name where it is used. Do not "
               "remove a using to make the error go away; other lines need it.",
        "card": "references/debugging.md",
        "check": "The build succeeds, and the window still shows the control.",
        "source": "https://github.com/AjayVardhu/db-addin-builder/blob/main/TESTING.md",
        "evidence": "Reproduced in a build",
        "sample": "error CS0104: 'TextBox' is an ambiguous reference between 'System.Windows.Controls.TextBox' and "
                  "'Autodesk.Revit.UI.TextBox'",
    },
    {
        "id": "msb3277-revit-desktop",
        "title": "Build warning about conflicting versions of System.Drawing or Microsoft.VisualBasic",
        "patterns": [r"MSB3277[\s\S]{0,300}(System\.Drawing|Microsoft\.VisualBasic)",
                     r"conflicts between different versions of \"(System\.Drawing|Microsoft\.VisualBasic)\""],
        "where": "C# build for Revit 2025 or later (.NET 8 or 10), with RevitAPI.dll referenced from the Revit folder",
        "cause": "Revit's API files use Windows Forms as well as WPF. A project that turns on only WPF gets an "
                 "older stand-in for those two libraries, and the build reports the mismatch.",
        "fix": "Add <UseWindowsForms>true</UseWindowsForms> beside <UseWPF>true</UseWPF> in the project file. "
               "The starter project has it.",
        "card": "references/debugging.md",
        "check": "The build for that year finishes with 0 warnings.",
        "source": "https://github.com/AjayVardhu/db-addin-builder/blob/main/TESTING.md",
        "evidence": "Reproduced in a build",
        "sample": "warning MSB3277: Found conflicts between different versions of \"System.Drawing\" that could not "
                  "be resolved.",
    },
    {
        "id": "collector-no-filter",
        "title": "A FilteredElementCollector was read before any filter was applied",
        "patterns": [r"collector does not have a filter applied",
                     r"iteration of elements is not permitted without a filter"],
        "where": "C#, pyRevit or Dynamo, at ToElements, ToElementIds, FirstElement or a loop over the collector",
        "cause": "FilteredElementCollector(doc) alone is not allowed to return anything. Revit requires at least one "
                 "filter before elements are read.",
        "fix": "Say what you want: OfCategory(BuiltInCategory.OST_Doors) or OfClass(typeof(Wall)), plus "
               "WhereElementIsNotElementType() for placed elements. Avoid asking for every element in the model; "
               "it is the slowest query there is.",
        "card": "references/speed.md (card 10)",
        "check": "Run the tool: no exception, and the count it reports matches a schedule of the same category.",
        "source": "https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/732b4a0d-62d8-b86d-120b-8ea3d9713b34.htm",
        "evidence": "From docs",
        "sample": "Autodesk.Revit.Exceptions.InvalidOperationException: The collector does not have a filter applied. "
                  "Extraction or iteration of elements is not permitted without a filter.",
    },
    {
        "id": "csv-ascii-encode",
        "title": "Text with accents or non-Latin letters written to a file opened the Python 2 way",
        "patterns": [r"'ascii' codec can't encode character", r"UnicodeEncodeError[\s\S]{0,40}'ascii' codec"],
        "where": "pyRevit with the default IronPython 2.7 engine, writing a CSV or text file",
        "cause": "The file was opened with plain open(path, 'w') or 'wb'. That file accepts only ASCII, so the first "
                 "element name, Mark or Comment with an accent, a degree sign or non-Latin text stops the export "
                 "part way through.",
        "fix": "Open the file with an encoding: codecs.open(path, 'w', encoding='utf-8-sig'), which Excel also reads "
               "correctly, or use the starter's lib/dbcsv.py (write_csv, read_csv).",
        "card": "references/data-exchange.md",
        "check": "Put an accented letter in one element's Comments, export, and open the file in Excel: the letter "
                 "shows correctly and every row is there.",
        "source": "https://docs.python.org/2.7/library/codecs.html#codecs.open",
        "evidence": "Ran in IronPython 2.7.12",
        "sample": "UnicodeEncodeError: 'ascii' codec can't encode character '\\u65E5' in position 9: ordinal not in "
                  "range(128)",
    },
    {
        "id": "json-dumps-non-ascii",
        "title": "json.dumps or json.dump fails on text with accents or non-Latin letters",
        "patterns": [r"'unknown' codec can't decode byte", r"json[\\/]encoder\.py", r"\bjson\.dumps?\b",
                     r"json[\s\S]{0,600}'ascii' codec can't encode character",
                     r"encoder\.py[\s\S]{0,600}codec can't (?:en|de)code"],
        "where": "pyRevit with the default IronPython 2.7 engine, saving settings or data as JSON",
        "cause": "In IronPython 2.7.12 json.dumps and json.dump fail when the data holds a letter outside ASCII. "
                 "An accented Latin letter gives \"'unknown' codec can't decode byte\"; a Chinese character gives "
                 "\"'ascii' codec can't encode character\", raised inside json. It takes only "
                 "an accented family, view, sheet or user name, a degree sign, non-Latin text. The same script "
                 "works on a model whose names are plain English, so the fault appears late, on a real project.",
        "fix": "Write the JSON text with dbui.to_json(value) from the starter's lib/dbui.py and save it with "
               "io.open(path, 'w', encoding='utf-8'). Reading is not affected: json.load and json.loads work. "
               "The safety check reports this as py2-json-dumps.",
        "card": "references/pyrevit.md (card 8)",
        "check": "Put an accented letter in a value the tool saves (a view name such as 'Gepr\u00fcft'), run the "
                 "tool twice: the second run reads the saved value back unchanged.",
        "source": "https://github.com/AjayVardhu/db-addin-builder/blob/main/tests/ipy_dbui.py",
        "evidence": "Ran in IronPython 2.7.12",
        "sample": "UnicodeDecodeError: 'unknown' codec can't decode byte 0xfc in position 3: Unable to translate "
                  "bytes [FC] at index 3 from specified code page to Unicode.",
    },
    {
        "id": "symbol-not-active",
        "title": "Family type placed before it was activated",
        "patterns": [r"symbol is not active"],
        "where": "C# or pyRevit, NewFamilyInstance",
        "cause": "A family type that no instance in the model uses is inactive until something activates it, and "
                 "NewFamilyInstance refuses an inactive type.",
        "fix": "Inside the transaction, before placing: if not symbol.IsActive, call symbol.Activate() and "
               "doc.Regenerate().",
        "card": "references/families.md (card 12)",
        "check": "Delete every instance of a door type, then run the tool with that type: it places the door, and one "
                 "Ctrl+Z removes it.",
        "source": "https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/4a037d33-8251-2a50-5470-c98320e2faff.htm",
        "evidence": "From docs",
        "sample": "Autodesk.Revit.Exceptions.ArgumentException: The symbol is not active. Parameter name: symbol",
    },
    {
        "id": "editfamily-in-transaction",
        "title": "EditFamily called while a transaction is open",
        "patterns": [r"currently modifiable.*EditFamily", r"before calling EditFamily"],
        "where": "C# or pyRevit, editing a loaded family",
        "cause": "doc.EditFamily (and reloading the family into the project) needs the project to have no open "
                 "transaction. The command's transaction was still open.",
        "fix": "Commit or roll back the project's transaction first. Edit the family in its own transaction on the "
               "family document, close it, then load it back with an IFamilyLoadOptions.",
        "card": "references/families.md (card 12)",
        "check": "Run the edit-and-reload on a family: no family document is left open, and the project gets one "
                 "Undo entry.",
        "source": "https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/56e636ee-5008-0ee5-9d6c-5f622dedfbcb.htm",
        "evidence": "From docs",
        "sample": "Autodesk.Revit.Exceptions.InvalidOperationException: The document is currently modifiable! Close "
                  "the transaction before calling EditFamily.",
    },
    {
        "id": "ifc-export-no-transaction",
        "title": "IFC export without an open transaction",
        "patterns": [r"forbidden because the document has no open transaction", r"\bIFC\b"],
        "where": "C# or pyRevit, Document.Export with IFCExportOptions",
        "cause": "IFC export may change the document while it works, so Revit requires an open transaction, even "
                 "though PDF and DWG export do not.",
        "fix": "Start a transaction, call doc.Export(folder, name, options), then roll the transaction back so the "
               "model is unchanged and nothing lands in the Undo list.",
        "card": "references/ifc-export.md (card 14)",
        "check": "Export a 3D view: the .ifc file is written, and the Undo list has no Export IFC entry.",
        "source": "https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/7efa4eb3-8d94-b8e7-f608-3dbae751331d.htm",
        "evidence": "From docs",
        "sample": "Autodesk.Revit.Exceptions.ModificationOutsideTransactionException: Modifying  is forbidden because "
                  "the document has no open transaction. (IFC export)",
    },
    {
        "id": "dockable-pane-registered",
        "title": "Docked panel registered twice",
        "patterns": [r"dockable pane .*already been registered", r"already been registered"],
        "where": "C# add-in or pyRevit startup.py",
        "cause": "Revit accepts one registration per panel id per session. The registration ran a second time: "
                 "from a ribbon command clicked again, or from pyRevit's startup.py after a reload.",
        "fix": "Register once at start-up: C# in IExternalApplication.OnStartup; pyRevit only when "
               "forms.is_registered_dockable_panel(PanelType) is False. Keep one fixed GUID per panel.",
        "card": "references/docked-panels.md (card 15)",
        "check": "Reload pyRevit (or restart Revit for C#): no error, and the panel opens where the user left it.",
        "source": "https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/3c913e04-4444-319e-04bb-61a4784b5d4d.htm",
        "evidence": "From docs",
        "sample": "Autodesk.Revit.Exceptions.ArgumentException: A dockable pane with identifier "
                  "6f1c2a4e-3b7d-4c55-9a0e-2d8b7f41c9a3 has already been registered.",
    },
    {
        "id": "dockable-pane-not-created",
        "title": "Docked panel asked for with no model open",
        "patterns": [r"dockable pane has not been created yet"],
        "where": "C# or pyRevit, GetDockablePane or open_dockable_panel",
        "cause": "Revit creates add-in panels only when a model is open. With no model open, the panel does not exist "
                 "yet, even though it is registered.",
        "fix": "Show the panel only from a ribbon button (available only with a model open), and catch the error "
               "with a message: \"Open a project first.\"",
        "card": "references/docked-panels.md (card 15)",
        "check": "Close every model and click the panel button: a plain message, no error window.",
        "source": "https://forums.autodesk.com/t5/revit-api-forum/getdockablepane-throws-exception-when-no-document-open/m-p/9058347",
        "evidence": "From forum",
        "sample": "Autodesk.Revit.Exceptions.ArgumentException: The requested dockable pane has not been created "
                  "yet. Parameter name: id",
    },
]

REQUIRED = ("id", "title", "patterns", "where", "cause", "fix", "card", "check", "source", "evidence", "sample")


def decode(text):
    """Return entries that match text, best first, as (score, entry)."""
    hits = []
    for entry in ERRORS:
        score = sum(1 for p in entry["patterns"] if re.search(p, text, re.IGNORECASE | re.DOTALL))
        if score:
            hits.append((score, entry))
    hits.sort(key=lambda h: -h[0])
    return hits


def format_entry(entry):
    lines = [
        "{}  [{}]".format(entry["title"], entry["id"]),
        "  Where:    {}".format(entry["where"]),
        "  Cause:    {}".format(entry["cause"]),
        "  Fix:      {}".format(entry["fix"]),
        "  Read:     {}".format(entry["card"]),
        "  Check:    {}".format(entry["check"]),
        "  Source:   {}  ({})".format(entry["source"], entry["evidence"]),
    ]
    return "\n".join(lines)


NO_MATCH = (
    "No known match. Next steps:\n"
    "  1. Copy the FULL error text, including the first line and the exception type.\n"
    "  2. Note the Revit year and build, and for pyRevit the version and engine (pyRevit tab > About).\n"
    "  3. Note what was selected and which click caused it.\n"
    "  4. Match the symptom to a card in SKILL.md section 2, or search the Revit API forum with the exact message."
)


def errors_markdown():
    out = [
        "# Error decoder",
        "",
        "**Status:** Each entry carries its own evidence level, as marked. No entry has been reproduced in Revit by "
        "this project yet.",
        "",
        "Generated from `scripts/db_decode.py`. Do not edit by hand; run "
        "`python scripts/db_decode.py --md > references/errors.md`.",
        "",
        "Use when someone pastes an error from Revit, pyRevit, Visual Studio or a build log. Match the exact text, "
        "then give the cause, the fix, the card and the check. If you can run code, run `python scripts/db_decode.py -` "
        "and paste the error instead of reading this file.",
        "",
        "Evidence: `From docs` = in Autodesk or pyRevit documentation or source. `From forum` = seen in the Revit API "
        "forum or similar with an accepted answer. `Ran in Revit <year>` = reproduced by this project (TESTING.md). "
        "`Ran in IronPython 2.7.12` = reproduced by this project in pyRevit's default engine, outside Revit. "
        "`Reproduced in a build` = a compiler error this project got from a real build against the Revit API.",
        "",
        "| Message contains | What it means | Card | Evidence |",
        "|---|---|---|---|",
    ]
    for e in ERRORS:
        key = e["sample"].split(":")[-1].strip() if e["sample"].count(":") and len(e["sample"].split(":")[-1].strip()) > 20 else e["sample"]
        key = key.replace("|", "/")
        if len(key) > 90:
            key = key[:87] + "..."
        out.append("| {} | {} | {} | {} |".format(key, e["title"], e["card"].split(";")[0], e["evidence"]))
    out.append("")
    for e in ERRORS:
        out += [
            "## {} (`{}`)".format(e["title"], e["id"]),
            "",
            "- **Where:** {}".format(e["where"]),
            "- **Cause:** {}".format(e["cause"]),
            "- **Fix:** {}".format(e["fix"]),
            "- **Card:** {}".format(e["card"]),
            "- **Check in Revit:** {}".format(e["check"]),
            "- **Source:** {} ({})".format(e["source"], e["evidence"]),
            "",
        ]
    out.append("Not listed? Ask for the full error text, Revit year and build, pyRevit version and engine, and what "
               "was selected; then match the symptom to a card.")
    return "\n".join(out) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description="Decode a Revit / pyRevit error message.")
    parser.add_argument("source", nargs="?", help="the error text in quotes, a file that holds it, or - for stdin")
    parser.add_argument("--md", action="store_true", help="print references/errors.md")
    parser.add_argument("--all", action="store_true", help="show every match, not just the best three")
    args = parser.parse_args(argv)

    if args.md:
        sys.stdout.write(errors_markdown())
        return 0
    if not args.source:
        parser.print_help()
        return 2
    if args.source == "-":
        text = sys.stdin.read()
    elif os.path.isfile(args.source):
        with io.open(args.source, encoding="utf-8", errors="replace") as handle:
            text = handle.read()
    else:
        text = args.source                      # the error text itself
    hits = decode(text)
    if not hits:
        print(NO_MATCH)
        return 1
    shown = hits if args.all else hits[:3]
    print("\n\n".join(format_entry(e) for _, e in shown))
    if len(hits) > len(shown):
        print("\n({} more possible matches; use --all)".format(len(hits) - len(shown)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
