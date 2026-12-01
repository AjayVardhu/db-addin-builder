// Revit external command: rename every Level to UPPER CASE in a workshared model.
// Assumptions (no questions possible):
//  - Revit 2022+ API (.NET Framework 4.8 / .NET 8 both fine); no other dependencies.
//  - Upper-casing uses the invariant culture so results don't depend on the user's locale.
//  - Levels owned by another user (not checked out by us, or out of date) cannot be edited;
//    we try to check them out first and report any that fail instead of throwing.
//  - If upper-casing would collide with another level's name (e.g. "Level 1" and "LEVEL 1"
//    both exist) that level is skipped and reported.
//  - Linked-model levels are not touched (only levels in the active document).

using System;
using System.Collections.Generic;
using System.Linq;
using System.Text;
using Autodesk.Revit.Attributes;
using Autodesk.Revit.DB;
using Autodesk.Revit.UI;

namespace AV.Commands
{
    [Transaction(TransactionMode.Manual)]
    public class LevelsToUpperCaseCommand : IExternalCommand
    {
        public Result Execute(ExternalCommandData commandData, ref string message, ElementSet elements)
        {
            Document doc = commandData.Application.ActiveUIDocument.Document;

            if (doc.IsFamilyDocument)
            {
                message = "Open a project document (not a family).";
                return Result.Failed;
            }

            var levels = new FilteredElementCollector(doc)
                .OfClass(typeof(Level))
                .Cast<Level>()
                .ToList();

            // Only levels whose name actually changes.
            var targets = levels
                .Where(l => l.Name != l.Name.ToUpperInvariant())
                .ToList();

            if (targets.Count == 0)
            {
                TaskDialog.Show("Levels to upper case", "All levels are already upper case.");
                return Result.Succeeded;
            }

            var skipped = new List<string>();

            // Workshared: try to check out the elements (and get them up to date) first.
            if (doc.IsWorkshared)
            {
                ICollection<ElementId> ids = targets.Select(l => l.Id).ToList();
                ICollection<ElementId> checkedOut = WorksharingUtils.CheckoutElements(doc, ids);
                var okIds = new HashSet<ElementId>(checkedOut);

                var editable = new List<Level>();
                foreach (Level l in targets)
                {
                    if (okIds.Contains(l.Id))
                    {
                        editable.Add(l);
                        continue;
                    }

                    // Not newly checked out; may already be ours.
                    CheckoutStatus status = WorksharingUtils.GetCheckoutStatus(doc, l.Id, out string owner);
                    ModelUpdatesStatus upd = WorksharingUtils.GetModelUpdatesStatus(doc, l.Id);
                    if (status == CheckoutStatus.OwnedByCurrentUser && upd != ModelUpdatesStatus.UpdatedInCentral)
                    {
                        editable.Add(l);
                    }
                    else if (status == CheckoutStatus.OwnedByOtherUser)
                    {
                        skipped.Add($"{l.Name}: owned by {owner}");
                    }
                    else
                    {
                        skipped.Add($"{l.Name}: cannot check out (out of date? reload latest)");
                    }
                }
                targets = editable;
            }

            // Names currently in use (case-insensitive, as Revit compares them).
            var used = new HashSet<string>(levels.Select(l => l.Name), StringComparer.OrdinalIgnoreCase);
            int renamed = 0;

            using (var t = new Transaction(doc, "Rename levels to upper case"))
            {
                t.Start();

                foreach (Level l in targets)
                {
                    string oldName = l.Name;
                    string newName = oldName.ToUpperInvariant();

                    // Revit treats names case-insensitively? Not guaranteed, so do a simple
                    // collision check against other levels' exact names.
                    bool collides = levels.Any(o => o.Id != l.Id && o.Name == newName);
                    if (collides)
                    {
                        skipped.Add($"{oldName}: '{newName}' already exists");
                        continue;
                    }

                    try
                    {
                        l.Name = newName;
                        renamed++;
                    }
                    catch (Exception ex)
                    {
                        skipped.Add($"{oldName}: {ex.Message}");
                    }
                }

                t.Commit();
            }

            var sb = new StringBuilder();
            sb.AppendLine($"Renamed {renamed} of {levels.Count} level(s).");
            if (skipped.Count > 0)
            {
                sb.AppendLine();
                sb.AppendLine("Skipped:");
                foreach (string s in skipped) sb.AppendLine(" - " + s);
            }
            TaskDialog.Show("Levels to upper case", sb.ToString());

            return Result.Succeeded;
        }
    }
}
