# Card 12 - Families: load, place and edit them the way Revit expects

**Status:** From docs (Revit API reference 2026 and the pyRevit 6.5.5 source; each fact names its source below). C#: Compiles 2021-2027. Not yet run in Revit by this project.

## Symptom

- "The symbol is not active" when the tool places a door or a tag.
- "The document is currently modifiable! Close the transaction before calling EditFamily."
- The tool loads a family and the project's own type values are silently replaced by the ones in the file.
- `LoadFamily` returns false and the next line fails because the family variable is null.
- The tool opens families to fix them and leaves them open in memory, or tries to open an in-place family.

## Why

A family lives in two places: the `.rfa` file and the copy loaded into the project. Loading, reloading, editing and placing each have their own rules about transactions, and the defaults AI assistants assume (overwrite values, place any type, edit inside the command's transaction) are the opposite of what a careful user wants.

## Wrong code AI usually writes

```csharp
// Edits inside the command's transaction, reloads with no options, places an inactive type.
using (var t = new Transaction(doc, "Update family"))
{
    t.Start();
    Document famDoc = doc.EditFamily(family);          // throws: the project has an open transaction
    famDoc.LoadFamily(doc);                            // no IFamilyLoadOptions: cannot reload over the old one
    doc.Create.NewFamilyInstance(point, symbol, level, StructuralType.NonStructural);  // symbol not active
    t.Commit();
}
```

## The four jobs

| Job | Transaction | What to watch |
|---|---|---|
| **Load from a file** `doc.LoadFamily(path, options, out family)` | Inside the project's transaction | Returns false when nothing was loaded, often because the same family is already there. Then find it by name (the file name without `.rfa`) and say "already loaded". |
| **Reload over an existing family** | `IFamilyLoadOptions` decides | `OnFamilyFound` returns true to reload; `overwriteParameterValues` false keeps the values users set in the project. Ask before overwriting; the default is to keep them. |
| **Edit a loaded family** `doc.EditFamily(family)` then `famDoc.LoadFamily(doc, options)` | No open transaction in the project for either call; the family document has its own transaction | Skip `family.IsInPlace` and `!family.IsEditable` with a reason. Close the family document with `Close(false)` in `finally`. In the family, set `FamilyManager.CurrentType` before any `Set`; it is null when the family has no type. |
| **Place an instance** `doc.Create.NewFamilyInstance(...)` | Inside the project's transaction | `if (!symbol.IsActive) symbol.Activate();` first. Pick the overload from `family.FamilyPlacementType` (level, host, work plane, view). |

Loading and placing in one transaction is one Undo step. An edit-and-reload is one Undo step in the project too, because Revit opens the load's transaction itself.

## Right pattern - C#

```csharp
/// <summary>Reload answers for an existing family. Keeps project values unless the user chose to overwrite.</summary>
public class KeepValuesLoadOptions : IFamilyLoadOptions
{
    private readonly bool overwrite;
    public KeepValuesLoadOptions(bool overwrite) { this.overwrite = overwrite; }

    public bool OnFamilyFound(bool familyInUse, out bool overwriteParameterValues)
    {
        overwriteParameterValues = overwrite;
        return true;
    }

    public bool OnSharedFamilyFound(Family sharedFamily, bool familyInUse,
                                    out FamilySource source, out bool overwriteParameterValues)
    {
        source = FamilySource.Family;
        overwriteParameterValues = overwrite;
        return true;
    }
}

/// <summary>Load a family file, or find it when it is already in the project. Call inside a transaction.</summary>
public static Family LoadOrFind(Document doc, string path, out bool wasLoaded)
{
    Family family;
    wasLoaded = doc.LoadFamily(path, new KeepValuesLoadOptions(false), out family);
    if (family != null) return family;
    string name = System.IO.Path.GetFileNameWithoutExtension(path);
    foreach (Family existing in new FilteredElementCollector(doc).OfClass(typeof(Family)))
        if (existing.Name == name) return existing;
    return null;                                   // report: "<file> could not be loaded"
}

/// <summary>Place one instance on a level. Call inside a transaction.</summary>
public static FamilyInstance PlaceOnLevel(Document doc, FamilySymbol symbol, XYZ point, Level level)
{
    if (!symbol.IsActive)
    {
        symbol.Activate();
        doc.Regenerate();                          // the activated type's geometry exists after this
    }
    return doc.Create.NewFamilyInstance(point, symbol, level,
        Autodesk.Revit.DB.Structure.StructuralType.NonStructural);
}

/// <summary>Edit a loaded family and load it back. Call with no transaction open in the project.</summary>
public static string EditAndReload(Document doc, Family family, Func<Document, bool> edit)
{
    if (family.IsInPlace) return "In-place family - edit it in the model";
    if (!family.IsEditable) return "Revit does not allow this family to be edited";
    Document famDoc = doc.EditFamily(family);
    try
    {
        bool kept;
        using (var t = new Transaction(famDoc, "Edit family"))
        {
            t.Start();
            if (famDoc.FamilyManager.CurrentType == null) famDoc.FamilyManager.NewType("Default");
            kept = edit(famDoc) && t.Commit() == TransactionStatus.Committed;
            if (t.HasStarted() && !t.HasEnded()) t.RollBack();
        }
        if (!kept) return "Revit did not keep the change in the family";
        famDoc.LoadFamily(doc, new KeepValuesLoadOptions(false));
        return null;                               // null = done
    }
    finally
    {
        famDoc.Close(false);
    }
}
```

## Right pattern - pyRevit (IronPython 2.7)

pyRevit's own loader (`pyrevit.revit.db.create.FamilyLoaderOptionsHandler`) sets the out values through `.Value`, the same way as below. Its default overwrites project values; this one keeps them.

```python
import os
import clr
from pyrevit import revit, DB

doc = revit.doc


class KeepValuesLoadOptions(DB.IFamilyLoadOptions):
    def __init__(self, overwrite=False):
        self.overwrite = overwrite

    def OnFamilyFound(self, familyInUse, overwriteParameterValues):
        overwriteParameterValues.Value = self.overwrite
        return True

    def OnSharedFamilyFound(self, sharedFamily, familyInUse, source, overwriteParameterValues):
        source.Value = DB.FamilySource.Family
        overwriteParameterValues.Value = self.overwrite
        return True


def load_or_find(path):
    """Call inside a transaction. Returns (family or None, was_loaded)."""
    ref = clr.Reference[DB.Family]()
    loaded = doc.LoadFamily(path, KeepValuesLoadOptions(), ref)
    if ref.Value is not None:
        return ref.Value, loaded
    name = os.path.splitext(os.path.basename(path))[0]
    for fam in DB.FilteredElementCollector(doc).OfClass(DB.Family):
        if fam.Name == name:
            return fam, False
    return None, False


def activate(symbol):
    """Call inside a transaction, before NewFamilyInstance."""
    if not symbol.IsActive:
        symbol.Activate()
        doc.Regenerate()
```

## Rules

- Load and place inside the project's transaction. `EditFamily` and the reload from a family document run with no transaction open in the project: finish the command's transaction first.
- Never overwrite the project's parameter values on reload unless the user chose it. Say which was done: "Reloaded Door-Single, project values kept."
- Activate a type before placing it.
- A false from `LoadFamily` is a result to report, not an error to hide: "Door-Single was already loaded - nothing changed."
- Close every family document the tool opened, in `finally`, without saving unless saving is the job.
- Skip in-place and non-editable families and list them with the reason.
- In a batch over many families, open, change, reload and close one family at a time.

## Sources

- `Document.EditFamily`: "may not be called if the document is currently modifiable (has an open transaction) or is in a read-only state" (API reference 2026).
- `Document.LoadFamily(Document, IFamilyLoadOptions)`: `InvalidOperationException` when the target document is modifiable, and when an `IFamilyLoadOptions` method returns false (API reference 2026). `RevitUIFamilyLoadOptions` shows the user's own prompts.
- `Document.LoadFamily(String, IFamilyLoadOptions, Family)`: returns true when the whole family was loaded (API reference 2026). That it is called inside a transaction, and that false often means already loaded: pyRevit 6.5.5 `pyrevit/revit/db/create.py`, `load_family`.
- `NewFamilyInstance`: `ArgumentException` "if the symbol is not active"; `FamilySymbol.Activate`: geometry is empty until the document is regenerated (API reference 2026).
- `FamilyManager.CurrentType`: "only the current family type is editable ... null if there is no type in the family" (API reference 2026).

## Verify (5 minutes, on a disposable model)

1. Delete every instance of a door family from the model, keep the family loaded, and set one of its type values in the project. Run a tool that places that door type: it places without "not active", and Undo removes it in one step.
2. Run the load step with the same `.rfa`: the result says it was already loaded, and the type value you set is unchanged.
3. Run an edit-and-reload on the same family: it ends with no family document left open (Window menu), one Undo entry, and the project value still unchanged.
4. Run it on an in-place family: it is listed as skipped with the reason.
