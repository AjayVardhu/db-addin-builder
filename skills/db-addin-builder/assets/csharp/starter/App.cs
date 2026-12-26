// Runs when Revit starts. It creates the ribbon buttons and nothing else:
// anything slow here delays Revit's start for every user (architecture check A2).
using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using System.Windows.Media.Imaging;
using Autodesk.Revit.UI;

namespace DbStarter
{
    public class App : IExternalApplication
    {
        private const string TabName = "DbStarter";
        private const string PanelName = "Tools";

        private readonly List<PushButton> _buttons = new List<PushButton>();
        private string _folder;

        public Result OnStartup(UIControlledApplication application)
        {
            string dll = Assembly.GetExecutingAssembly().Location;
            _folder = Path.GetDirectoryName(dll);

            try { application.CreateRibbonTab(TabName); }
            catch (Autodesk.Revit.Exceptions.ArgumentException) { }      // the tab already exists

            RibbonPanel panel = null;                                    // reuse the panel if another add-in made it
            foreach (RibbonPanel existing in application.GetRibbonPanels(TabName))
                if (existing.Name == PanelName) panel = existing;
            if (panel == null) panel = application.CreateRibbonPanel(TabName, PanelName);
            AddButton(panel, dll, "Report", "Doors\nWithout Mark", typeof(ReportCommand),
                "Lists doors with an empty Mark. Reads only; the model is not changed.");
            AddButton(panel, dll, "Write", "Set\nComments", typeof(WriteCommand),
                "Sets Comments on the selected elements. One undo step. Reports what was skipped.");
            AddButton(panel, dll, "Rename", "Rename\nViews", typeof(RenameCommand),
                "Find and replace in the names of the views you tick, with a preview. One undo step.");
            AddButton(panel, dll, "Number", "Renumber\nSheets", typeof(NumberCommand),
                "Renumbers the sheets you tick with a prefix and a start number, with a preview. One undo step.");
            AddButton(panel, dll, "Pick", "Pick\nWall", typeof(PickCommand),
                "Asks you to pick a wall and reports its length in project units. Esc cancels.");
            AddButton(panel, dll, "Editor", "Comment\nEditor", typeof(ModelessCommand),
                "A window that stays open while you work. Apply sets Comments on the selection.");

            ApplyIcons();
#if !PRE2024
            application.ThemeChanged += OnThemeChanged;
#endif
            return Result.Succeeded;
        }

        public Result OnShutdown(UIControlledApplication application)
        {
#if !PRE2024
            application.ThemeChanged -= OnThemeChanged;
#endif
            return Result.Succeeded;
        }

#if !PRE2024
        private void OnThemeChanged(object sender, Autodesk.Revit.UI.Events.ThemeChangedEventArgs e)
        {
            ApplyIcons();
            Theme.RefreshAll();         // windows that are open follow the new theme
        }
#endif

        private void AddButton(RibbonPanel panel, string dll, string name, string text, Type command, string tooltip)
        {
            var data = new PushButtonData("DbStarter." + name, text, dll, command.FullName);
            var button = (PushButton)panel.AddItem(data);
            button.ToolTip = tooltip + "  (DbStarter " + Assembly.GetExecutingAssembly().GetName().Version.ToString(3) + ")";
            _buttons.Add(button);
        }

        /// <summary>Light or dark icons, to match Revit's theme. Missing files leave the button without an icon.</summary>
        private void ApplyIcons()
        {
            string suffix = Compat.IsDarkTheme() ? ".dark.png" : ".png";
            BitmapImage large = Load("icon32" + suffix);
            BitmapImage small = Load("icon16" + suffix);
            foreach (PushButton button in _buttons)
            {
                button.LargeImage = large;
                button.Image = small;
            }
        }

        private BitmapImage Load(string fileName)
        {
            string path = Path.Combine(_folder, "Resources", fileName);
            if (!File.Exists(path)) return null;
            try
            {
                var image = new BitmapImage();
                image.BeginInit();
                image.CacheOption = BitmapCacheOption.OnLoad;     // read now, do not keep the file locked
                image.UriSource = new Uri(path);
                image.EndInit();
                image.Freeze();
                return image;
            }
            catch (Exception)
            {
                return null;                                  // a damaged icon must not stop the add-in loading
            }
        }
    }
}
