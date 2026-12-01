// Revit 2026 add-in command: prompt for an element ID, select it, show its category name.
// Assumptions:
// - Revit 2026 targets .NET 8; ElementId uses a 64-bit long (ElementId.Value; IntegerValue is obsolete/removed).
// - Input is requested with a WPF/WinForms-free approach: a small WinForms dialog (System.Windows.Forms),
//   since TaskDialog has no text input. Project must be net8.0-windows with UseWindowsForms=true.
// - The add-in manifest (.addin file) must point to this class: ElementIdSelector.SelectByIdCommand.

using System;
using System.Collections.Generic;
using System.Drawing;
using System.Windows.Forms;
using Autodesk.Revit.Attributes;
using Autodesk.Revit.DB;
using Autodesk.Revit.UI;

namespace ElementIdSelector
{
    [Transaction(TransactionMode.ReadOnly)]
    public class SelectByIdCommand : IExternalCommand
    {
        public Result Execute(ExternalCommandData commandData, ref string message, ElementSet elements)
        {
            UIDocument uidoc = commandData.Application.ActiveUIDocument;
            if (uidoc == null)
            {
                message = "No active document.";
                return Result.Failed;
            }
            Document doc = uidoc.Document;

            string input = PromptForText("Select Element by ID", "Enter the element ID number:");
            if (input == null)
                return Result.Cancelled; // user cancelled

            if (!long.TryParse(input.Trim(), out long idValue))
            {
                TaskDialog.Show("Select by ID", "'" + input + "' is not a valid number.");
                return Result.Cancelled;
            }

            Element element = doc.GetElement(new ElementId(idValue));
            if (element == null)
            {
                TaskDialog.Show("Select by ID", "No element with ID " + idValue + " exists in this document.");
                return Result.Cancelled;
            }

            // Select the element (may fail to show if hidden or in a different view; selection still applies).
            uidoc.Selection.SetElementIds(new List<ElementId> { element.Id });

            // Some elements (e.g. certain internal elements) have no category.
            string categoryName = element.Category != null ? element.Category.Name : "(no category)";
            TaskDialog.Show("Select by ID",
                "Selected element " + idValue + "\nCategory: " + categoryName);

            return Result.Succeeded;
        }

        // Simple modal input dialog; returns null if cancelled.
        private static string PromptForText(string title, string label)
        {
            using (var form = new Form())
            using (var lbl = new Label())
            using (var box = new TextBox())
            using (var ok = new Button())
            using (var cancel = new Button())
            {
                form.Text = title;
                form.FormBorderStyle = FormBorderStyle.FixedDialog;
                form.StartPosition = FormStartPosition.CenterScreen;
                form.MinimizeBox = false;
                form.MaximizeBox = false;
                form.ClientSize = new Size(300, 100);

                lbl.Text = label;
                lbl.SetBounds(12, 12, 276, 20);
                box.SetBounds(12, 36, 276, 24);
                ok.Text = "OK";
                ok.DialogResult = DialogResult.OK;
                ok.SetBounds(132, 68, 75, 26);
                cancel.Text = "Cancel";
                cancel.DialogResult = DialogResult.Cancel;
                cancel.SetBounds(213, 68, 75, 26);

                form.Controls.AddRange(new Control[] { lbl, box, ok, cancel });
                form.AcceptButton = ok;
                form.CancelButton = cancel;

                return form.ShowDialog() == DialogResult.OK ? box.Text : null;
            }
        }
    }
}
