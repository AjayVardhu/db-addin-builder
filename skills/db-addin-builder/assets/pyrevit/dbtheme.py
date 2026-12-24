# -*- coding: utf-8 -*-
"""One look for every window of this extension, in Revit's light and dark theme. From db.Addin Builder.

    import dbtheme
    dbtheme.apply(self)        # in the window's __init__, after WPFWindow.__init__

The colours and control styles are in dbtheme.xaml, beside this file. In the XAML use the names
(Db.Muted, Db.Primary ...), never a colour. Without this call the same window opens in plain Windows
colours, so a missing file never stops a tool.

Call apply again to follow a theme change, but only while Revit has given the tool control: in the
command, in an external event or in a Revit event handler (it reads Revit's theme).
Engine: IronPython 2.7 (pyRevit default).
"""
import io
import os

XAML_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dbtheme.xaml")


def is_dark():
    """True when Revit shows its dark theme. Always False before Revit 2024, which has none."""
    try:
        from Autodesk.Revit.UI import UITheme, UIThemeManager
        return UIThemeManager.CurrentTheme == UITheme.Dark
    except Exception:
        return False


def apply(root, dark=None):
    """Give a window or panel the theme. Returns True when it was applied.

    Windows' high contrast mode wins: there the window keeps the user's own system colours.
    """
    try:
        import clr
        clr.AddReference("PresentationFramework")
        from System.Windows import SystemParameters
        from System.Windows.Controls import Control
        from System.Windows.Markup import XamlReader

        merged = root.Resources.MergedDictionaries
        for old in [d for d in merged if d.Contains("Db.Window") or d.Contains("Db.Light")]:
            merged.Remove(old)
        if SystemParameters.HighContrast:
            root.ClearValue(Control.BackgroundProperty)
            root.ClearValue(Control.ForegroundProperty)
            return False
        with io.open(XAML_FILE, "r", encoding="utf-8") as handle:
            theme = XamlReader.Parse(handle.read())
        merged.Add(theme["Db.Dark" if (is_dark() if dark is None else dark) else "Db.Light"])
        merged.Add(theme)
        root.SetResourceReference(Control.BackgroundProperty, "Db.Window")
        root.SetResourceReference(Control.ForegroundProperty, "Db.Text")
        return True
    except Exception:
        return False                # the look is never worth stopping the tool for
