# Card 15 - Docked panels: register at startup, follow the active model, write through an external event

**Status:** From docs (Revit API reference 2026, Revit API Developer's Guide "Dockable Dialog Panes", Autodesk Revit API forum, and the pyRevit source of 4.8.16, 5.3.1, 6.5.5 and 7.1.0; each fact names its source below). C#: Compiles 2021-2027. Not yet run in Revit by this project.

A docked panel is a window that lives in Revit's own frame, like Properties or the Project Browser: it docks to an edge, tabs behind another panel, or floats, and Revit remembers where the user put it. It stays open across models and sessions.

## Choose the window first

| The tool | Use | Card |
|---|---|---|
| Runs once and reports | No window, or a result message | 2, 6 |
| Needs a few inputs, then runs | A dialog (modal): Revit waits until it closes | references/ux-patterns.md |
| Stays open for one job on one model, closed when the job is done | A floating window (modeless) | 1 |
| Stays open all day, beside the model, for many models | A docked panel | this card |

When the user cannot say, suggest the dialog: it is the simplest and the safest. Suggest a docked panel only for a tool people keep in view while they work (a checker, a browser of families or sheets, a palette of actions).

## Symptom

- "A dockable pane with identifier ... has already been registered" after a pyRevit reload, or when the button that registers it is clicked twice.
- The panel button does nothing, or "The requested dockable pane has not been created yet" when no model is open.
- The panel's button changes the model and Revit stops with "outside of API context", or crashes later.
- The panel shows data from the model the user left: the user switches projects and Apply writes to the wrong one, or fails on an element that is not in this model.
- Registration code put in a ribbon button: the panel only exists after the user clicks it, and the layout Revit remembered is lost.

## Why

Revit asks each add-in for its panels while it builds its user interface, and keeps them for the session. Registering is a start-up job, done once per panel id. Revit creates the panel itself only when a model is open. A panel's buttons run like a floating window's: Revit is not waiting for them, so every model change goes through an external event (card 1). Unlike a floating window, a panel outlives any one model, so it must follow the active model instead of holding on to the one it was opened with.

## Wrong code AI usually writes

```csharp
// In a ribbon command: registers on every click, after models are open, and writes from the click.
public Result Execute(ExternalCommandData data, ref string message, ElementSet elements)
{
    var panel = new ToolsPage();
    data.Application.RegisterDockablePane(new DockablePaneId(Guid.NewGuid()), "Tools", panel);
    panel.ApplyButton.Click += (s, e) =>
    {
        var doc = data.Application.ActiveUIDocument.Document;       // kept from the command
        using (var t = new Transaction(doc, "Apply")) { t.Start(); /* ... */ t.Commit(); }  // outside API context
    };
    return Result.Succeeded;
}
```

A new `Guid` each time is a new panel each time; Revit forgets its position and the old ones stay registered.

## Right pattern - C#

Register in `IExternalApplication.OnStartup` with a fixed id. Create the external event there too. Follow the active model through `ViewActivated`. A ribbon command only shows the panel.

```csharp
public class PanelApp : IExternalApplication
{
    // Fixed for the life of the tool: Revit stores the user's layout under this id.
    public static readonly DockablePaneId PaneId = new DockablePaneId(new Guid("6f1c2a4e-3b7d-4c55-9a0e-2d8b7f41c9a3"));
    private static ExternalEvent panelEvent;
    private static CommentsPanel panel;

    public Result OnStartup(UIControlledApplication app)
    {
        var handler = new PanelHandler();
        panelEvent = ExternalEvent.Create(handler);
        panel = new CommentsPanel(handler, panelEvent);
        app.RegisterDockablePane(PaneId, "Set Comments", panel);
        app.ViewActivated += (sender, e) => panel.ShowModel(e.Document);
        app.ControlledApplication.DocumentClosing += (sender, e) => panel.ShowModel(null);
        return Result.Succeeded;
    }

    public Result OnShutdown(UIControlledApplication app)
    {
        panelEvent?.Dispose();
        return Result.Succeeded;
    }
}

/// <summary>Runs queued panel work inside Revit's turn, on the model active at that moment.</summary>
public sealed class PanelHandler : IExternalEventHandler
{
    public Func<UIApplication, string> Work;
    public Action<UIApplication, string> Done;

    public void Execute(UIApplication app)
    {
        if (Work == null) return;
        string result = "Could not finish. Check the selection and try again.";
        try { result = Work(app); }
        catch (Exception) { /* log; never show raw exception text */ }
        finally { Work = null; }
        Done?.Invoke(app, result);
    }

    public string GetName() => "Set Comments";
}

/// <summary>The panel itself: a WPF page that Revit docks. Built in code here; XAML works the same.</summary>
public class CommentsPanel : System.Windows.Controls.Page, IDockablePaneProvider
{
    private readonly PanelHandler handler;
    private readonly ExternalEvent panelEvent;
    private readonly System.Windows.Controls.TextBlock modelText = new System.Windows.Controls.TextBlock();
    private readonly System.Windows.Controls.TextBox valueBox = new System.Windows.Controls.TextBox();
    private readonly System.Windows.Controls.Button applyButton = new System.Windows.Controls.Button { Content = "Apply to selection" };
    private readonly System.Windows.Controls.TextBlock statusText = new System.Windows.Controls.TextBlock();

    public CommentsPanel(PanelHandler handler, ExternalEvent panelEvent)
    {
        this.handler = handler;
        this.panelEvent = panelEvent;
        var stack = new System.Windows.Controls.StackPanel { Margin = new System.Windows.Thickness(10) };
        stack.Children.Add(modelText);
        stack.Children.Add(valueBox);
        stack.Children.Add(applyButton);
        stack.Children.Add(statusText);
        Content = stack;
        applyButton.Click += Apply_Click;
        handler.Done = (app, result) =>               // Execute runs on Revit's thread, which owns the panel
        {
            ShowModel(app.ActiveUIDocument?.Document);
            statusText.Text = result;
        };
        ShowModel(null);
    }

    public void SetupDockablePane(DockablePaneProviderData data)
    {
        data.FrameworkElement = this;
        data.InitialState = new DockablePaneState
        {
            DockPosition = DockPosition.Tabbed,
            TabBehind = DockablePanes.BuiltInDockablePanes.ProjectBrowser
        };
        data.VisibleByDefault = false;                // the user opens it from the ribbon
    }

    /// <summary>Name the model the panel acts on, and disable Apply when there is none.</summary>
    public void ShowModel(Document doc)
    {
        bool usable = doc != null && !doc.IsFamilyDocument;
        modelText.Text = usable ? "Model: " + doc.Title : "Open a project to use this panel.";
        applyButton.IsEnabled = usable && handler.Work == null;
    }

    private void Apply_Click(object sender, System.Windows.RoutedEventArgs e)
    {
        if (handler.Work != null) return;
        string value = valueBox.Text;                 // read the panel now; no Revit calls in a click
        applyButton.IsEnabled = false;
        statusText.Text = "Waiting for Revit...";
        handler.Work = app => SetComments(app, value);
        try
        {
            if (panelEvent.Raise() == ExternalEventRequest.Accepted) return;
        }
        catch (Exception) { }
        handler.Work = null;
        applyButton.IsEnabled = true;
        statusText.Text = "Revit did not accept Apply. Try again when it is ready.";
    }

    private static string SetComments(UIApplication app, string value)
    {
        UIDocument uidoc = app.ActiveUIDocument;
        if (uidoc == null || uidoc.Document.IsFamilyDocument) return "Open a project first. Nothing was changed.";
        Document doc = uidoc.Document;
        var targets = new List<Parameter>();
        int skipped = 0;
        foreach (ElementId id in uidoc.Selection.GetElementIds())
        {
            Parameter p = doc.GetElement(id)?.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS);
            if (p == null || p.IsReadOnly || p.StorageType != StorageType.String) { skipped++; continue; }
            if (doc.IsWorkshared && (WorksharingUtils.GetCheckoutStatus(doc, id) == CheckoutStatus.OwnedByOtherUser ||
                    WorksharingUtils.GetModelUpdatesStatus(doc, id) == ModelUpdatesStatus.UpdatedInCentral ||
                    WorksharingUtils.GetModelUpdatesStatus(doc, id) == ModelUpdatesStatus.DeletedInCentral)) { skipped++; continue; }
            if ((p.AsString() ?? "") != value) targets.Add(p);
        }
        if (targets.Count == 0) return doc.Title + ": no selected element needs this change. Nothing was changed.";
        using (var t = new Transaction(doc, "Set Comments"))
        {
            if (t.Start() != TransactionStatus.Started) return "Revit did not start the edit. Nothing was changed.";
            int changed = 0;
            foreach (Parameter p in targets) if (p.Set(value)) changed++;
            if (t.Commit() != TransactionStatus.Committed) return "Revit did not keep the edit. Nothing was changed.";
            return doc.Title + ": changed " + changed + ", skipped " + (skipped + targets.Count - changed);
        }
    }
}

/// <summary>The ribbon button: shows the panel. Ribbon buttons are available only with a model open.</summary>
[Transaction(TransactionMode.ReadOnly)]
public class ShowPanelCommand : IExternalCommand
{
    public Result Execute(ExternalCommandData data, ref string message, ElementSet elements)
    {
        data.Application.GetDockablePane(PanelApp.PaneId).Show();
        return Result.Succeeded;
    }
}
```

## Right pattern - pyRevit (IronPython 2.7)

pyRevit has the same three steps built in (`forms.WPFPanel`, `forms.register_dockable_panel`, `forms.open_dockable_panel`) in 4.8.16, 5.3.1, 6.5.5 and 7.1.0. Registration goes in the extension's `startup.py`, which pyRevit runs when it loads and again on every reload, so it is guarded with `forms.is_registered_dockable_panel`. This is the pattern of pyRevit's own developer sample (`pyRevitDevTools.extension/startup.py`).

The complete files are in the skill:

- `assets/pyrevit/panel_startup.py`, copied to `MyTools.extension/startup.py`
- `assets/pyrevit/panel_ui.xaml`, copied to `MyTools.extension/panel_ui.xaml`
- `assets/pyrevit/panel_open_script.py`, the `script.py` of the button that opens it

The core of `startup.py`:

```python
class CommentsPanel(forms.WPFPanel):
    panel_id = PANEL_ID                          # fixed for the life of the tool
    panel_title = PANEL_TITLE
    panel_source = op.join(op.dirname(__file__), "panel_ui.xaml")
    initial_state = first_position()             # tabbed behind the Project Browser

    def __init__(self):
        forms.WPFPanel.__init__(self)
        self.handler = ApplyHandler(self)
        self.ex_event = UI.ExternalEvent.Create(self.handler)
        self.show_model(None)


if not forms.is_registered_dockable_panel(CommentsPanel):
    PANEL = forms.register_dockable_panel(CommentsPanel, default_visible=False)
    HOST_APP.uiapp.ViewActivated += framework.EventHandler[UI.Events.ViewActivatedEventArgs](on_view_activated)
    HOST_APP.app.DocumentClosing += framework.EventHandler[DB.Events.DocumentClosingEventArgs](on_document_closing)
```

The panel's placement settings (`initial_state`, `editor_interaction`) are read from pyRevit 6.x; pyRevit 4.8.16 and 5.3.1 set only the page and whether it is visible by default, and ignore the attributes, so setting `initial_state` is safe in every version. On 4.8 and 5 Revit chooses the first place.

## Rules

- Register once, at start-up: C# in `IExternalApplication.OnStartup`, pyRevit in the extension's `startup.py` with the `is_registered_dockable_panel` guard. Never in a ribbon command.
- One fixed id (a GUID written in the code) per panel, for the life of the tool. Revit keeps the user's dock position under it.
- Every model change from the panel goes through an `ExternalEvent` created at start-up (card 1). One request at a time; the button stays disabled until the result comes back.
- The panel acts on the model active when Revit runs the work, never on a model stored earlier. Show the model's name in the panel, update it on `ViewActivated`, and name the model in every result.
- No model open, or a family open: Apply is disabled and the panel says what to open. The show-panel button needs a model, because Revit creates the panel only then.
- Keep element ids, never `Element` objects, and re-read them inside the handler (rule 8).
- Read the panel's controls in the click; touch them from the handler only through the result callback.
- Start hidden (`VisibleByDefault = false`) unless the user wants it open on every start. A panel tabbed behind the Project Browser is the least intrusive first position.
- Everything else on a panel follows the same rules as any screen: references/ux-defaults.md, and Revit's light and dark theme from 2024 (`dbtheme.apply` in pyRevit, `Theme.Apply` in C#: references/ux-look.md).

## Sources

- `UIControlledApplication.RegisterDockablePane(DockablePaneId, String, IDockablePaneProvider)`: `ArgumentException` "if a dockable pane with identifier %id% has already been registered" (API reference 2026). `IDockablePaneProvider.SetupDockablePane`: called during initialization of the user interface (API reference 2026).
- `DockablePaneProviderData.FrameworkElement` and `InitialState`; `DockPosition` Top, Bottom, Left, Right, Floating or Tabbed; `TabBehind`; the page subclassing `System.Windows.Controls.Page`; `UIApplication.GetDockablePane` and `DockablePane.Show` / `Hide`: Revit API Developer's Guide, "Dockable Dialog Panes".
- Registered before any model is opened, and `GetDockablePane` failing with "has not been created yet" when no model is open: Autodesk Revit API forum, "How to force the DockablePane to start hidden?" and "GetDockablePane throws exception when no document open".
- pyRevit: `forms.WPFPanel` (`panel_id`, `panel_title`, `panel_source`), `register_dockable_panel(panel_type, default_visible=True)`, `is_registered_dockable_panel`, `open_dockable_panel` in 4.8.16, 5.3.1, 6.5.5 and 7.1.0; `initial_state` and `editor_interaction` in 6.5.5 and 7.1.0; registration in `startup.py` with the guard in `pyRevitDevTools.extension/startup.py` (6.5.5).

## Verify (10 minutes, on disposable models)

1. Install the panel and start Revit. Open a project. Click the button: the panel opens tabbed behind the Project Browser and names the project.
2. Select three elements, type a value, click Apply: the result names the project and the count; one Undo entry.
3. Open a second project and switch to it: the panel names the second project. Apply writes only there.
4. Close every project: the panel says to open a project and Apply is disabled.
5. Reload pyRevit (or restart Revit for C#): no "already registered" error; the panel is where you left it.
6. Dock it on the right, restart Revit: it comes back on the right.
