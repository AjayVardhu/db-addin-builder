// One look for every window of this add-in, in Revit's light and dark theme.
// Colours and control styles are in Theme.xaml; use the names (Db.Muted, Db.Primary ...), never a colour.
// Call Theme.Apply(window) once, when the window is built. App.cs calls Theme.RefreshAll when the user
// switches Revit's theme, so open windows follow. Windows' high contrast mode wins over both themes.
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Interop;
using System.Windows.Markup;

namespace DbStarter
{
    public static class Theme
    {
        private static readonly List<WeakReference<FrameworkElement>> _roots = new List<WeakReference<FrameworkElement>>();

        /// <summary>Gives a window or a docked panel the theme. Call it while Revit has given the add-in control.</summary>
        public static void Apply(FrameworkElement root)
        {
            _roots.Add(new WeakReference<FrameworkElement>(root));
            Paint(root);
            var window = root as Window;
            if (window != null) window.SourceInitialized += delegate { PaintTitleBar(window); };
        }

        /// <summary>Paints every open window again after a theme change.</summary>
        public static void RefreshAll()
        {
            foreach (WeakReference<FrameworkElement> reference in _roots.ToList())
            {
                FrameworkElement root;
                if (!reference.TryGetTarget(out root)) { _roots.Remove(reference); continue; }
                Paint(root);
                var window = root as Window;
                if (window != null) PaintTitleBar(window);
            }
        }

        private static void Paint(FrameworkElement root)
        {
            var merged = root.Resources.MergedDictionaries;
            foreach (ResourceDictionary old in merged.Where(d => d.Contains("Db.Window") || d.Contains("Db.Light")).ToList())
                merged.Remove(old);
            if (SystemParameters.HighContrast)          // the user's own system colours win
            {
                root.ClearValue(Control.BackgroundProperty);
                root.ClearValue(Control.ForegroundProperty);
                return;
            }
            ResourceDictionary theme = Load();
            if (theme == null) return;                  // the look is never worth stopping the tool for
            merged.Add((ResourceDictionary)theme[Compat.IsDarkTheme() ? "Db.Dark" : "Db.Light"]);
            merged.Add(theme);
            root.SetResourceReference(Control.BackgroundProperty, "Db.Window");
            root.SetResourceReference(Control.ForegroundProperty, "Db.Text");
        }

        private static ResourceDictionary Load()
        {
            try
            {
                using (Stream stream = Assembly.GetExecutingAssembly().GetManifestResourceStream("Theme.xaml"))
                    return stream == null ? null : (ResourceDictionary)XamlReader.Load(stream);
            }
            catch (XamlParseException) { return null; }
        }

        /// <summary>Dark title bar on Windows 10 (20H1) and later; older versions ignore the request.</summary>
        private static void PaintTitleBar(Window window)
        {
            IntPtr handle = new WindowInteropHelper(window).Handle;
            if (handle == IntPtr.Zero) return;          // not open yet, or already closed
            int dark = Compat.IsDarkTheme() && !SystemParameters.HighContrast ? 1 : 0;
            DwmSetWindowAttribute(handle, 20, ref dark, sizeof(int));    // 20 = DWMWA_USE_IMMERSIVE_DARK_MODE
        }

        [DllImport("dwmapi.dll")]
        private static extern int DwmSetWindowAttribute(IntPtr window, int attribute, ref int value, int size);
    }
}
