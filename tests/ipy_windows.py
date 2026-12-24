# -*- coding: utf-8 -*-
# db-check: skip-file -- a test, not a Revit tool
"""Draws the starters' windows with real WPF, in IronPython 2.7.12, light and dark, at 100% and 150%.

  ipy.exe tests/ipy_windows.py <folder for the pictures>

Checks what stand-ins cannot: the theme file loads, dbtheme.apply works, the preview binds to Python
objects, and no text is cut off at the window's smallest size. Runs outside Revit.
"""
import io
import os
import re
import sys

import clr
for name in ("PresentationFramework", "PresentationCore", "WindowsBase", "System.Xaml"):
    clr.AddReference(name)
from System import Action
from System.IO import FileMode, FileStream
from System.Threading import ApartmentState, Thread, ThreadStart
from System.Windows import FrameworkElement, Point, SizeToContent, Window, Thickness, WindowStartupLocation
from System.Windows.Controls import CheckBox, ComboBox, Frame, RadioButton, StackPanel, TextBlock, ProgressBar, Button, TextBox
from System.Windows.Markup import XamlReader
from System.Windows.Media import PixelFormats, SolidColorBrush, VisualTreeHelper
from System.Windows.Media.Imaging import BitmapFrame, PngBitmapEncoder, RenderTargetBitmap
from System.Windows.Threading import DispatcherPriority

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "..", "skills", "db-addin-builder", "assets", "pyrevit")
sys.path.insert(0, ASSETS)
import dbtheme
import dbui

OUT = os.path.abspath(sys.argv[1])
if not os.path.isdir(OUT):
    os.makedirs(OUT)
failures = []


def load(name):
    with io.open(os.path.join(ASSETS, name), "r", encoding="utf-8") as handle:
        return XamlReader.Parse(re.sub(r' Click="\w+"', "", handle.read()))


def settle(root):
    root.UpdateLayout()
    root.Dispatcher.Invoke(DispatcherPriority.ApplicationIdle, Action(lambda: None))


def children(element):
    for i in range(VisualTreeHelper.GetChildrenCount(element)):
        child = VisualTreeHelper.GetChild(element, i)
        yield child
        for inner in children(child):
            yield inner


def picture(window, name, scale):
    settle(window)
    root = VisualTreeHelper.GetChild(window, 0)          # the client area with its background
    bitmap = RenderTargetBitmap(int(root.ActualWidth * scale), int(root.ActualHeight * scale), 96 * scale, 96 * scale,
                                PixelFormats.Pbgra32)
    bitmap.Render(root)
    encoder = PngBitmapEncoder()
    encoder.Frames.Add(BitmapFrame.Create(bitmap))
    stream = FileStream(os.path.join(OUT, name + ".png"), FileMode.Create)
    encoder.Save(stream)
    stream.Close()
    print("%s: %d x %d" % (name, bitmap.PixelWidth, bitmap.PixelHeight))


def check(condition, message):
    if not condition:
        failures.append(message)


def fill_dialog(window, empty=False):
    names = ["M_Single-Flush", "M_Double-Flush", "M_Single-Glass"]
    rows = [] if empty else [
        dbui.PreviewRow("%s [%d]" % (names[i % 3], 348211 + i), "" if i % 4 == 0 else "30 min", "60 min") for i in range(39)]
    window.Title = "Set Fire Rating"
    window.FindName("scope_tb").Text = "Set 'Fire Rating' on 42 doors from the selection."
    window.FindName("value_tb").Text = "60 min"
    window.FindName("summary_tb").Text = "Will change: %d.  Will skip: %d." % (len(rows), 42 - len(rows))
    window.FindName("reasons_tb").Text = "42 - Already '60 min'" if empty else "2 - Owned by another user\n1 - Already '60 min'"
    window.FindName("preview_lb").ItemsSource = rows
    window.FindName("ok_btn").Content = "Set" if empty else "Set on 39 doors"
    window.FindName("ok_btn").IsEnabled = not empty


def controls():
    """Every control the theme styles, on one sheet."""
    window = Window(Title="Controls", Width=360, SizeToContent=SizeToContent.Height)
    panel = StackPanel(Margin=Thickness(16))
    combo = ComboBox(Margin=Thickness(0, 8, 0, 8))
    for text in ("Level 1", "Level 2"):
        combo.Items.Add(text)
    combo.SelectedIndex = 0
    parts = [TextBlock(Text="Controls"), combo, CheckBox(Content="Include 4 issued sheets"),
             CheckBox(Content="Skip pinned views", IsChecked=True), CheckBox(Content="Some of them", IsThreeState=True, IsChecked=None),
             RadioButton(Content="Active view (318 doors)", IsChecked=True), RadioButton(Content="Whole model (1,240 doors)"),
             CheckBox(Content="Not available here", IsEnabled=False), TextBox(Text="Read only here", IsEnabled=False, Margin=Thickness(0, 8, 0, 8)),
             ProgressBar(Value=40, Maximum=100, Margin=Thickness(0, 4, 0, 12)), Button(Content="Select the skipped elements")]
    for part in parts:
        panel.Children.Add(part)
    for name in ("Error", "Warning", "Success"):
        line = TextBlock(Text=name + ": the word says it, the colour supports it", Margin=Thickness(0, 6, 0, 0))
        line.SetResourceReference(TextBlock.ForegroundProperty, "Db." + name)
        panel.Children.Add(line)
    parts[0].SetResourceReference(FrameworkElement.StyleProperty, "Db.Title")
    window.Content = panel
    return window


def show(window, dark, name, scale, smallest=False):
    window.ShowActivated = False
    window.WindowStartupLocation = WindowStartupLocation.Manual
    window.Left = window.Top = 0
    check(dbtheme.apply(window, dark), name + ": the theme was not applied")
    check(dbtheme.apply(window, dark), name + ": the theme was not applied the second time")
    check(window.Resources.MergedDictionaries.Count == 2, name + ": the theme is there twice")
    if smallest:
        window.Width, window.Height = window.MinWidth, window.MinHeight
    window.Show()
    settle(window)
    wanted = "#FF2F3540" if dark else "#FFF5F6F7"
    check(isinstance(window.Background, SolidColorBrush) and str(window.Background.Color) == wanted, name + ": wrong background")
    for part in list(children(window)):
        if isinstance(part, Button) and part.IsVisible:
            text = [c for c in children(part) if isinstance(c, TextBlock)]
            check(not text or text[0].ActualWidth + 1 >= text[0].DesiredSize.Width, name + ": button text is cut off")
            spot = part.TranslatePoint(ORIGIN, window)
            check(spot.X >= 0 and spot.X + part.ActualWidth <= window.ActualWidth, name + ": a button is outside the window")
    picture(window, name, scale)


def main():
    for dark, theme in ((False, "light"), (True, "dark")):
        window = load("window.xaml")
        fill_dialog(window)
        show(window, dark, "dialog-" + theme, 2)
        texts = [c.Text for c in children(window.FindName("preview_lb")) if isinstance(c, TextBlock)]
        check("60 min" in texts and "(empty)" in texts and "M_Single-Flush [348211]" in texts,
              "the preview does not show the Python rows: %r" % texts[:6])
        heads = dict((c.Text, c.TranslatePoint(ORIGIN, window).X) for c in children(window)
                     if isinstance(c, TextBlock) and c.Text in ("Element", "Now", "After"))
        cells = dict((c.Text, c.TranslatePoint(ORIGIN, window).X) for c in children(window.FindName("preview_lb"))
                     if isinstance(c, TextBlock))
        for head, cell in (("Element", "M_Single-Flush [348211]"), ("Now", "(empty)"), ("After", "60 min")):
            check(abs(heads[head] - cells[cell]) < 1.5, "%s: heading %s is not above its column (%s, %s)" % (
                theme, head, heads[head], cells[cell]))
        window.Close()

        window = load("window.xaml")
        fill_dialog(window, empty=True)
        show(window, dark, "dialog-nothing-to-change-" + theme, 1.5)
        window.Close()

        window = load("window.xaml")
        fill_dialog(window)
        show(window, dark, "dialog-smallest-" + theme, 1.5, smallest=True)
        window.Close()

        window = load("modeless_ui.xaml")
        window.FindName("value_tb").Text = "Check fire rating"
        show(window, dark, "modeless-" + theme, 1.5)
        window.Close()

        show(controls(), dark, "controls-" + theme, 1.5)

        page = load("panel_ui.xaml")
        page.FindName("model_tb").Text = "Model: Tower A - Architecture"
        page.FindName("apply_btn").IsEnabled = True
        check(dbtheme.apply(page, dark), "panel: the theme was not applied")
        holder = Window(Title="Panel", Width=300, Height=280, Content=Frame(Content=page))
        holder.ShowActivated = False
        holder.Show()
        settle(holder)
        picture(holder, "panel-" + theme, 1.5)
        holder.Close()


ORIGIN = Point(0, 0)
error = []


def run():
    try:
        main()
    except Exception:
        import traceback
        error.append(traceback.format_exc())


thread = Thread(ThreadStart(run))
thread.SetApartmentState(ApartmentState.STA)
thread.Start()
thread.Join()
for line in error + failures:
    print("FAILED: " + line)
if error or failures:
    sys.exit(1)
print("all windows drawn")
