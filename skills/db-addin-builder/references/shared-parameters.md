# Card 13 - Shared parameters: add them by GUID, leave the user's file alone

**Status:** From docs (Revit API reference 2026 and the Revit API Developer's Guide; each fact names its source below). C#: Compiles 2021-2027. Not yet run in Revit by this project.

## Symptom

- After the tool runs, Revit's Manage > Shared Parameters points at a temporary file, or at the tool's file instead of the office's.
- The project gets a second "Fire Rating" that schedules and tags do not see, because it has a different GUID.
- The parameter was added to doors, and walls lost it, or the other way round.
- `BindingMap.Insert` returns false and the tool reports success.
- The code breaks in Revit 2023 or 2025 on `ParameterType` or `BuiltInParameterGroup`.

## Why

A shared parameter is identified by its GUID, not its name. The GUID comes from the shared parameter file, and the path to that file is one setting for the whole Revit session: when a tool changes `Application.SharedParametersFilename`, it changes it for the user. A binding ties one definition to one set of categories, so inserting a new set replaces nothing and `ReInsert` replaces everything.

## Wrong code AI usually writes

```csharp
app.SharedParametersFilename = @"C:\Temp\ours.txt";            // the user's setting is now lost
DefinitionGroup group = app.OpenSharedParameterFile().Groups.Create("Data");
Definition def = group.Definitions.Create(
    new ExternalDefinitionCreationOptions("Fire Rating", SpecTypeId.String.Text));  // new GUID every time
doc.ParameterBindings.Insert(def, app.Create.NewInstanceBinding(cats), GroupTypeId.Data);  // result ignored
```

## Right pattern - C#

```csharp
/// <summary>Open a shared parameter file without leaving the user's setting changed.</summary>
public static ExternalDefinition FindDefinition(Autodesk.Revit.ApplicationServices.Application app,
                                                string sharedFile, Guid guid)
{
    string before = app.SharedParametersFilename;
    try
    {
        app.SharedParametersFilename = sharedFile;
        DefinitionFile file = app.OpenSharedParameterFile();      // null if the file does not exist
        if (file == null) return null;
        foreach (DefinitionGroup group in file.Groups)
            foreach (Definition definition in group.Definitions)
            {
                ExternalDefinition external = definition as ExternalDefinition;
                if (external != null && external.GUID == guid) return external;
            }
        return null;
    }
    finally
    {
        app.SharedParametersFilename = before;                    // put the user's file back
    }
}

/// <summary>Bind a shared parameter to more categories without dropping the ones it already has.
/// Call inside a transaction. Returns false when Revit refused the binding.</summary>
public static bool BindToCategories(Document doc, ExternalDefinition definition,
                                    IEnumerable<BuiltInCategory> wanted, bool instance)
{
    var app = doc.Application;
    CategorySet categories = app.Create.NewCategorySet();
    // The project's own copy of the parameter, found by GUID; null when the project does not have it yet.
    SharedParameterElement inProject = SharedParameterElement.Lookup(doc, definition.GUID);
    Definition key = inProject != null ? (Definition)inProject.GetDefinition() : definition;
    Binding existing = inProject != null ? doc.ParameterBindings.get_Item(key) : null;
    ElementBinding existingElements = existing as ElementBinding;
    if (existingElements != null)
        foreach (Category category in existingElements.Categories) categories.Insert(category);
    foreach (BuiltInCategory bic in wanted)
    {
        Category category = Category.GetCategory(doc, bic);
        if (category != null && category.AllowsBoundParameters) categories.Insert(category);
    }
    Binding binding = instance ? (Binding)app.Create.NewInstanceBinding(categories)
                               : app.Create.NewTypeBinding(categories);
#if PRE2022
    return existing == null
        ? doc.ParameterBindings.Insert(definition, binding, BuiltInParameterGroup.PG_DATA)
        : doc.ParameterBindings.ReInsert(key, binding, BuiltInParameterGroup.PG_DATA);
#else
    return existing == null
        ? doc.ParameterBindings.Insert(definition, binding, GroupTypeId.Data)
        : doc.ParameterBindings.ReInsert(key, binding, GroupTypeId.Data);
#endif
}

/// <summary>Read or write a shared parameter by GUID, never by name.</summary>
public static Parameter SharedParameter(Element element, Guid guid)
{
    return element.get_Parameter(guid);                          // null when the element does not have it
}
```

`SharedParameterElement.Lookup(doc, guid)` finds the project's own copy of the parameter by GUID. Its `GetDefinition()` is the key the project's binding map uses, so the existing categories are read and replaced through it.

## Right pattern - pyRevit (IronPython 2.7)

```python
from pyrevit import revit, DB

doc = revit.doc
app = doc.Application


def find_definition(shared_file, guid):
    """guid is a System.Guid. The user's shared parameter file setting is restored."""
    before = app.SharedParametersFilename
    try:
        app.SharedParametersFilename = shared_file
        def_file = app.OpenSharedParameterFile()
        if def_file is None:
            return None
        for group in def_file.Groups:
            for definition in group.Definitions:
                if isinstance(definition, DB.ExternalDefinition) and definition.GUID == guid:
                    return definition
        return None
    finally:
        app.SharedParametersFilename = before


def shared_value(element, guid):
    param = element.get_Parameter(guid)
    return param.AsString() if param is not None else None
```

## Rules

- Identify every shared parameter by its GUID: from the office's shared parameter file, or written in the tool's settings. Never create a new definition when the parameter already exists somewhere; a second GUID makes a second parameter.
- Save `Application.SharedParametersFilename` before changing it and restore it in `finally`.
- Before binding, read the existing binding and keep its categories. Only bind to categories where `AllowsBoundParameters` is true, and list the others as skipped.
- A definition is bound to instances or to types, not both. Ask which, and say it in the result: "Fire Rating added to Doors and Windows (instance)."
- Check the bool from `Insert` and `ReInsert`; false means nothing was bound.
- Data types and groups differ by Revit year: `SpecTypeId` and `GroupTypeId` from 2022, `ParameterType` and `BuiltInParameterGroup` before. Put the difference in the compatibility helper (card 7).
- In a family document, add the parameter with `FamilyManager.AddParameter(ExternalDefinition, groupTypeId, isInstance)`, and set `FamilyManager.CurrentType` before writing values (card 12).

## Sources

- `Application.OpenSharedParameterFile`: returns null if the file does not exist; the file name is set by `Application.SharedParametersFilename` (API reference 2026). That the setting applies to the session and code should restore it: Revit API Developer's Guide, "Working with the Definition File", and the Autodesk forum answer that buffers and restores it.
- `BindingMap.Insert(Definition, Binding, ForgeTypeId)`: "A parameter definition cannot be bound to both instances and types. If the Parameter binding already exists, post an error and return false." `BindingMap.ReInsert`: removes the existing binding and creates the new one; false when none existed (API reference 2026).
- `FamilyManager.AddParameter(ExternalDefinition, ForgeTypeId, Boolean)`: values cannot be set through `FamilyManager.Set` when there is no current type (API reference 2026).
- `ParameterType` internal from 2023, `BuiltInParameterGroup` removed in 2025: references/version-matrix.md.

## Verify (5 minutes, on a disposable model)

1. Note the path in Manage > Shared Parameters. Run the tool that adds a shared parameter to Doors from another file. Afterwards the path in Manage > Shared Parameters is unchanged.
2. Run it again for Windows: Manage > Project Parameters shows the parameter on Doors and Windows, once, with the same GUID.
3. Run it again for Doors: the result says nothing changed, and no second parameter of the same name appears.
4. Tag a door with a tag that uses this shared parameter: the tag shows the value the tool wrote.
