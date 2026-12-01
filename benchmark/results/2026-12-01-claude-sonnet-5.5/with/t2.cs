// Revit 2026 add-in command: type an element ID, select that element, show its category name.
//
// Target (assumed, marked as such):
//  - Revit 2026, C# add-in, one modal dialog, READ ONLY (selection only, no model write, no Transaction).
//  - Project targets net8.0-windows (loads in Revit 2026 and in 2026.5+ with the .NET 10 runtime),
//    <UseWPF>true</UseWPF>, references RevitAPI.dll and RevitAPIUI.dll with Private=false.
//  - You still need a .addin manifest with its own new AddInId GUID, pointing at this assembly and
//    the full class name "SelectByIdSample.SelectElementByIdCommand".
//
// ElementId note: in Revit 2026 ElementId.IntegerValue and new ElementId(int) are removed.
// This file uses the 64-bit ElementId.Value and new ElementId(long).
//
// Verified: read by hand against the skill's safety rules only. It has NOT been compiled or run in Revit.
// Check in Revit 2026: open a project, run the command, type the Id of a wall (Properties > Edit Type does
// not show it; use Manage > Inquire > Select by ID or the Id shown by Revit Lookup), press OK.
// Expected: the element becomes selected and a dialog shows its category name. Type abc: the OK
// button stays disabled with a message. Type an Id that does not exist: a message says so and
// the selection is unchanged. Press Esc: nothing changes.

using System;
using System.Collections.Generic;
using System.Globalization;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Interop;
using Autodesk.Revit.Attributes;
using Autodesk.Revit.DB;
using Autodesk.Revit.UI;

namespace SelectByIdSample
{
    // Read only: no Transaction is opened, so there is nothing to undo.
    [Transaction(TransactionMode.ReadOnly)]
    public class SelectElementByIdCommand : IExternalCommand
    {
        // Remembered between runs in the same Revit session so the user can press Enter again.
        private static string _lastText = "";

        public Result Execute(ExternalCommandData commandData, ref string message, ElementSet elements)
        {
            UIDocument uidoc = commandData.Application.ActiveUIDocument;
            if (uidoc == null)
            {
                TaskDialog.Show("Select Element by ID", "No project is open. Open a project, then run the command again.");
                return Result.Cancelled;
            }
            Document doc = uidoc.Document;

            try
            {
                // 1. Ask for the number first, before anything else (modal dialog, so API calls stay valid).
                long idValue;
                if (!AskForId(commandData.Application.MainWindowHandle, out idValue))
                    return Result.Cancelled; // Cancel or Esc: change nothing, say nothing.

                // 2. Re-fetch the element from the active document by the typed number.
                Element element = doc.GetElement(new ElementId(idValue));
                if (element == null)
                {
                    TaskDialog.Show("Select Element by ID",
                        "No element with ID " + idValue.ToString(CultureInfo.InvariantCulture) +
                        " exists in this project (" + doc.Title + ").\n\n" +
                        "Check the number. An ID from a different project or from a linked model will not be found here.");
                    return Result.Cancelled;
                }

                // 3. Select it (replaces the current selection). Selection is not a model change.
                uidoc.Selection.SetElementIds(new List<ElementId> { element.Id });

                // 4. Category name. Category can be null (for example some internal elements), so say so.
                // Category.Name is already shown in the user's Revit language.
                Category cat = element.Category;
                string catName = cat != null ? cat.Name : "(no category)";

                TaskDialog td = new TaskDialog("Select Element by ID");
                td.MainInstruction = "Category: " + catName;
                td.MainContent =
                    "Element ID: " + element.Id.Value.ToString(CultureInfo.InvariantCulture) + "\n" +
                    "Name: " + (string.IsNullOrEmpty(element.Name) ? "(no name)" : element.Name) +
                    "\n\nThe element is now selected. If you cannot see it, it may be hidden or in another view.";
                td.CommonButtons = TaskDialogCommonButtons.Close;
                td.Show();

                return Result.Succeeded;
            }
            catch (Autodesk.Revit.Exceptions.OperationCanceledException)
            {
                return Result.Cancelled;
            }
            catch (Exception ex)
            {
                // Never show a raw exception: friendly text for the user, details go in the Revit journal / message.
                message = "The element could not be selected. " + ex.Message;
                TaskDialog.Show("Select Element by ID",
                    "Something went wrong and nothing was changed.\nRevit's journal has the details.");
                return Result.Failed;
            }
        }

        // Small modal input window built in code, so this stays a single file (WPF).
        // Returns false when the user cancels. OK stays disabled until the text is a valid whole number.
        private static bool AskForId(IntPtr revitWindow, out long idValue)
        {
            idValue = 0;
            long parsed = 0;

            Window win = new Window
            {
                Title = "Select Element by ID",
                Width = 360,
                SizeToContent = SizeToContent.Height,
                ResizeMode = ResizeMode.NoResize,
                WindowStartupLocation = WindowStartupLocation.CenterScreen,
                ShowInTaskbar = false
            };
            // Owner is Revit's main window so the dialog never hides behind Revit.
            new WindowInteropHelper(win).Owner = revitWindow;

            StackPanel panel = new StackPanel { Margin = new Thickness(14) };
            panel.Children.Add(new TextBlock { Text = "Element ID (a whole number):", Margin = new Thickness(0, 0, 0, 4) });

            TextBox box = new TextBox { Text = _lastText, Padding = new Thickness(3) };
            panel.Children.Add(box);

            TextBlock hint = new TextBlock { Margin = new Thickness(0, 6, 0, 0), TextWrapping = TextWrapping.Wrap };
            panel.Children.Add(hint);

            StackPanel buttons = new StackPanel
            {
                Orientation = Orientation.Horizontal,
                HorizontalAlignment = HorizontalAlignment.Right,
                Margin = new Thickness(0, 12, 0, 0)
            };
            // OK and Cancel bottom right, like Revit's own dialogs. Enter = OK, Esc = Cancel.
            Button ok = new Button { Content = "OK", Width = 80, IsDefault = true, Margin = new Thickness(0, 0, 8, 0) };
            Button cancel = new Button { Content = "Cancel", Width = 80, IsCancel = true };
            buttons.Children.Add(ok);
            buttons.Children.Add(cancel);
            panel.Children.Add(buttons);
            win.Content = panel;

            Action validate = delegate
            {
                string t = box.Text.Trim();
                if (t.Length == 0)
                {
                    hint.Text = "Type the ID number of the element.";
                    ok.IsEnabled = false;
                }
                else if (!long.TryParse(t, NumberStyles.None, CultureInfo.InvariantCulture, out parsed))
                {
                    // Icon-free text is enough here; the message says what is wrong and what to do.
                    hint.Text = "Not a valid ID. Use digits only, for example 123456.";
                    ok.IsEnabled = false;
                }
                else
                {
                    hint.Text = "";
                    ok.IsEnabled = true;
                }
            };

            box.TextChanged += delegate { validate(); };
            ok.Click += delegate
            {
                // Dialog is modal and closes before any API call, so Click only records the answer.
                win.DialogResult = true;
            };
            win.Loaded += delegate
            {
                box.Focus();
                box.SelectAll();
                validate();
            };

            bool? result = win.ShowDialog();
            if (result != true)
                return false;

            _lastText = box.Text.Trim();
            idValue = parsed;
            return true;
        }
    }
}
