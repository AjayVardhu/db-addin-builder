# Card 14 - IFC export: an export that needs a transaction, and settings the user already made

**Status:** From docs (Revit API reference 2026, Autodesk Platform Services blog, Autodesk Revit API forum; each fact names its source below). C#: Compiles 2021-2027. Not yet run in Revit by this project.

## Symptom

- "Modifying is forbidden because the document has no open transaction" on `doc.Export(..., IFCExportOptions)`, while PDF and DWG export work without one.
- The IFC file is not what the user gets from File > Export > IFC with the office setup: different entities, property sets or coordinates.
- The whole model is exported when the user meant one 3D view.
- An Undo entry "Export IFC" appears, or the tool leaves the model changed after an export.
- A batch over many models stops at the first model with no IFC exporter available.

## Why

IFC export may change the document while it works, so Revit requires an open transaction even though the user only wants a file. The tool rolls that transaction back afterwards, so the model is unchanged and nothing lands in the Undo list. `IFCExportOptions` exposes only a few settings as properties; everything else the IFC setup dialog offers (IFC version setup, property sets, coordinates, levels of detail) reaches the exporter as named options through `AddOption`, which is how the open-source Revit IFC add-in passes the user's saved setup.

## Wrong code AI usually writes

```csharp
var options = new IFCExportOptions();
options.FileVersion = IFCVersion.IFC2x3;
doc.Export(folder, doc.Title, options);       // throws: no open transaction; result ignored; whole model
```

## Right pattern - C#

```csharp
/// <summary>Export one 3D view to IFC and leave the model exactly as it was.
/// Returns null when the file was written, or the reason it was not.</summary>
public static string ExportViewToIfc(Document doc, View3D view, string folder, string fileName,
                                     IDictionary<string, string> namedOptions)
{
    if (!OptionalFunctionalityUtils.IsIFCAvailable())
        return "IFC export is not available in this Revit installation";

    var options = new IFCExportOptions();
    options.FilterViewId = view.Id;                       // only what this view shows
    if (namedOptions != null)
        foreach (KeyValuePair<string, string> pair in namedOptions)
            options.AddOption(pair.Key, pair.Value);      // the user's IFC setup, passed by name

    bool written;
    using (var t = new Transaction(doc, "Export IFC"))
    {
        t.Start();
        try
        {
            written = doc.Export(folder, fileName, options);
        }
        finally
        {
            if (t.HasStarted() && !t.HasEnded()) t.RollBack();   // export only: nothing is kept
        }
    }
    return written ? null : "Revit did not write the IFC file";
}
```

## Right pattern - pyRevit (IronPython 2.7)

```python
from pyrevit import revit, DB

doc = revit.doc


def export_view_to_ifc(view, folder, file_name, named_options=None):
    """Returns None when the file was written, or the reason it was not."""
    if not DB.OptionalFunctionalityUtils.IsIFCAvailable():
        return "IFC export is not available in this Revit installation"
    options = DB.IFCExportOptions()
    options.FilterViewId = view.Id
    for key, value in (named_options or {}).items():
        options.AddOption(key, value)
    t = DB.Transaction(doc, "Export IFC")
    t.Start()
    try:
        written = doc.Export(folder, file_name, options)
    finally:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
    return None if written else "Revit did not write the IFC file"
```

## Rules

- Open a transaction for IFC export and roll it back afterwards. This is the one place a transaction is rolled back on success: the job is a file, not a change to the model.
- Do not open that transaction inside another one: run the export after the command's own writes are committed, or in its own command.
- Ask which IFC setup the office uses before building (references/ask-first.md). Use the user's saved setup through named options; do not rebuild it from guesses. When the user only needs a quick file, say which defaults the export used.
- Set `FilterViewId` to the 3D view the user chose, and say so in the result: "Exported view '3D - IFC' to C:\Out\Tower.ifc".
- Check the bool from `Export` and report where the file is. Never overwrite an existing `.ifc` without saying so.
- For a batch of views or models, follow card 6 (progress with Cancel) and report each file that was not written with its reason.
- Running the export from a modeless window goes through an `ExternalEvent` like any other API call (card 1).
- IFC import and linking, and writing IFC from scratch, are separate jobs: use the official documentation for them (section 7 of SKILL.md).

## Sources

- `Document.Export(String, String, IFCExportOptions)`: "Exporting to IFC requires that document is modifiable, therefore there must be a transaction already open when this method is called"; `ModificationOutsideTransactionException`; `OptionalFunctionalityNotAvailableException` "The IFC module is not available in the installed Revit"; not during dynamic update (API reference 2026). `OptionalFunctionalityUtils.IsIFCAvailable`: "Checks whether IFC functionality is available in the installed Revit" (API reference 2026).
- `IFCExportOptions.FilterViewId`: "Id of the view whose visibility settings will govern the contents"; default `InvalidElementId` exports all model elements. `IFCExportOptions.AddOption(name, value)` (API reference 2026).
- Saved IFC setups are stored in the model by the Revit IFC add-in and passed to `IFCExportOptions` through `AddOption` when the user clicks Export: Autodesk Platform Services blog, "Export IFC from RVT using Revit Automation API - Part I" (February 2025), and the open-source exporter at github.com/Autodesk/revit-ifc.
- That PDF and DWG export need no transaction while IFC does, and rolling the export transaction back: Autodesk Revit API forum, "Export ifc access denied" and "IFC Export using Document.Export not working".

## Verify (5 minutes, on a disposable model)

1. Make a 3D view that hides one category. Run the export on that view: the `.ifc` file is written, and opening it in a viewer shows no element of the hidden category.
2. Look at Revit's Undo list: no "Export IFC" entry. The model has no unsaved change from the export.
3. Run it with the office's IFC setup passed as named options and compare with File > Export > IFC using the same setup: the same entity counts.
