# Safety check rules

**Status:** Generated from scripts/db_check.py. Do not edit by hand; run `python scripts/db_check.py --rules-md`.

These are the faults the safety check script looks for. When you can run code, run the script. When you cannot (a chat with no code execution), read the code against this list yourself before handing it over, and say that the check was done by reading, not by the script.

| Level | Rule | Card | What is wrong | Fix |
|---|---|---|---|---|
| ERROR | hard-unit | 3 Units | Hard-coded unit factor. This is wrong in any project that is not in the assumed unit. | Convert with UnitUtils.ConvertToInternalUnits / ConvertFromInternalUnits using the document's own unit. |
| ERROR | removed-units-api | 3 Units | Uses the old units API, removed in Revit 2022. | Use SpecTypeId / UnitTypeId (ForgeTypeId). See references/units.md. |
| ERROR | off-thread | 1 Threading | Work is started on another thread. The Revit API must only be called on Revit's own thread. | Keep Revit API calls in the command or an IExternalEventHandler. See references/threading.md. |
| ERROR | static-document | A3 Architecture | A Revit document or element is kept in a static field. It goes stale when the user switches or closes projects. | Take the document from the command's arguments each run; store ElementId, not Element. |
| ERROR | py2-fstring | 8 pyRevit | f-string. The default pyRevit engine (IronPython 2.7) cannot run it. | Use "...{}".format(value), or switch the script to CPython with '#! python3' on line 1. |
| ERROR | py2-syntax | 8 pyRevit | Python 3 only syntax. The default pyRevit engine (IronPython 2.7) cannot run it. | Remove type hints, nonlocal and async, or switch the script to CPython with '#! python3'. |
| ERROR | py2-modules | 8 pyRevit | This module is not available in the default pyRevit engine (IronPython 2.7). | Use os.path and the .NET libraries, or switch the script to CPython with '#! python3'. |
| ERROR | host-version-compare | 8 pyRevit | HOST_APP.version is text and is compared with a number. In IronPython 2.7 the result is silently wrong. | Use HOST_APP.is_newer_than(2023) / is_older_than(2024), or int(HOST_APP.version). |
| ERROR | dynamo-pyrevit | no-install | pyrevit is imported in a Dynamo script. It does not exist inside Dynamo. | Use RevitServices (DocumentManager, TransactionManager). See references/no-install.md. |
| ERROR | transaction-in-loop | 2 Transactions | A transaction is opened inside a loop, so each element becomes its own Undo entry. | Open one transaction around the loop, or wrap the steps in a TransactionGroup and Assimilate. |
| ERROR | collector-no-filter | 10 Speed | A FilteredElementCollector is read or looped over with no filter applied. Revit throws "The collector does not have a filter applied". | Add OfClass / OfCategory, or at least WhereElementIsNotElementType(). See references/speed.md. |
| WARN | element-id-int | 7 Versions | ElementId.IntegerValue is deprecated since Revit 2024, removed in Revit 2026, and fails on large ids. | Use .Value, or one compatibility helper if 2023 or older is supported. See references/version-matrix.md. |
| WARN | unnamed-transaction | 2 Transactions | Transaction has no meaningful name. The name is what the user sees in the Undo list. | Name it for what the user did, in Revit terms, for example "Renumber doors". |
| WARN | raw-exception | UX | A raw exception or stack trace is shown to the user. | Show a short message naming the elements and the next action; write details to a log. |
| WARN | pyrevit-unchecked-commit | 2 Transactions | pyRevit's 'with revit.Transaction(...)' does not tell the script when Revit refuses the commit, so the tool can report changes Revit did not keep. | Open DB.Transaction yourself and check Commit() returns TransactionStatus.Committed before reporting. See references/transactions.md. |
| WARN | builtin-param-by-name | Rule 11 Languages | Revit's own parameter looked up by its English name. Revit translates these names, so the tool finds nothing in Revit in another language. | Use the BuiltInParameter (C# get_Parameter(BuiltInParameter.X), pyRevit dbcompat.find_param(el, DB.BuiltInParameter.X)). |
| WARN | dynamo-own-transaction | no-install | A Transaction is opened directly in a Dynamo script. | Use TransactionManager.Instance.EnsureInTransaction(doc) and TransactionTaskDone(). |
| WARN | modeless-no-event | 1 Threading | A window is shown modeless (.Show()) and the file has no ExternalEvent. Its buttons cannot safely call the Revit API. | Use ShowDialog()/show_dialog() if the window need not stay open, otherwise route work through ExternalEvent. |
| WARN | unknown-forms-member | 8 pyRevit | A pyrevit.forms member that is not on the confirmed list. Assistants often invent these. | Check it exists in the installed pyRevit, or use a member listed in references/pyrevit.md. |
| WARN | dynamo-no-transaction | no-install | A Dynamo script writes to the model without TransactionManager. | Wrap writes in TransactionManager.Instance.EnsureInTransaction(doc) and TransactionTaskDone(). |
| WARN | heavy-startup | A2 Architecture | OnStartup does file, network or dialog work. This slows Revit's start for every user. | Create the ribbon only; load everything else when a command first runs. |
| WARN | pick-no-cancel | 9 Picking | The user is asked to pick in Revit and nothing in the file handles OperationCanceledException. Pressing Esc, the normal way to back out, ends in an error. | Catch Autodesk.Revit.Exceptions.OperationCanceledException around the pick and stop quietly, or use pyRevit's revit.pick_element(), which returns None on Esc. See references/picking.md. |
| WARN | pick-wrong-cancel-type | 9 Picking | A pick is guarded by catch (OperationCanceledException) and the file does not import Autodesk.Revit.Exceptions. That name then means System.OperationCanceledException, an unrelated type, so Esc still ends in an error. | Write catch (Autodesk.Revit.Exceptions.OperationCanceledException) in full. Accept this finding only if a global using brings in the Revit type. See references/picking.md. |
| WARN | collector-whole-model | 10 Speed | A FilteredElementCollector reads every element in the model, with no class or category filter. On a large model this is the slow part of the tool. | Narrow it with OfCategory / OfClass, or search only the active view: FilteredElementCollector(doc, view.Id). See references/speed.md. |
| WARN | collector-in-loop | 10 Speed | A whole-model FilteredElementCollector is created inside a loop, so the model is searched once per element. | Collect once before the loop and look the items up from a dictionary. See references/speed.md. |
| WARN | regenerate-in-loop | 10 Speed | doc.Regenerate() is called inside a loop. Each call makes Revit recalculate everything the changes so far affect. | Make all the changes first and regenerate once, only if the next step reads the new geometry. Commit regenerates by itself. See references/speed.md. |
| WARN | revitapi-copied | 7 Versions | A RevitAPI reference is not marked Private=false, so RevitAPI.dll may be copied next to the add-in. | Add <Private>false</Private> to the RevitAPI and RevitAPIUI references. |
| NOTE | workshared-unchecked | 5 Worksharing | The tool writes to elements and never checks worksharing ownership. | If models may be workshared, check WorksharingUtils.GetCheckoutStatus and report skipped elements. |

ERROR: fix before the user runs it. WARN: fix or explain why it is acceptable here. NOTE: mention if it applies.

A clean result means none of these known faults were found. It does not prove the tool works in Revit.
