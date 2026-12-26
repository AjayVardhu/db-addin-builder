// Renumbers the ticked sheets with a prefix and a start number, in the order of their present numbers.
// All or nothing: a half renumbered set would lose its order. For doors, rooms or grids change the items,
// Old and Write, for example  Old = e => e.get_Parameter(Mark)?.AsString() ?? "",
//                             Write = (e, text) => e.get_Parameter(Mark)?.Set(text) == true
using System.Collections.Generic;
using System.Linq;
using System.Text.RegularExpressions;
using Autodesk.Revit.Attributes;
using Autodesk.Revit.DB;
using Autodesk.Revit.UI;

namespace DbStarter
{
    [Transaction(TransactionMode.Manual)]
    public class NumberCommand : IExternalCommand
    {
        public Result Execute(ExternalCommandData commandData, ref string message, ElementSet elements)
        {
            Document doc = commandData.Application.ActiveUIDocument.Document;
            List<ViewSheet> sheets = new FilteredElementCollector(doc).OfClass(typeof(ViewSheet)).Cast<ViewSheet>()
                .OrderBy(s => s.SheetNumber, NaturalOrder.Instance).ToList();

            return new Job<ViewSheet>("Renumber Sheets", sheets)
            {
                Noun = "sheet", Verb = "Renumber", Done = "Renumbered",
                Choose = "Which sheets do you want to renumber?",
                Name = s => s.SheetNumber + " - " + s.Name,
                Old = s => s.SheetNumber,
                Unique = s => "sheet",                          // a number is used once in the model
                Everyone = sheets,
                AllOrNothing = true,
                Inputs = new JobInput[]
                {
                    new TextInput("prefix", "Prefix", "A-"), new TextInput("start", "Start at (001 keeps three digits)", "101")
                },
                Plan = (items, values) => NewNumbers(items.Count, values),
                Write = (s, text) => { s.SheetNumber = text; return true; }
            }.Run(commandData);
        }

        private static IEnumerable<Entry> NewNumbers(int count, JobValues values)
        {
            string prefix = values.Text("prefix"), start = values.Text("start").Trim();
            if (!Regex.IsMatch(start, "^[0-9]{1,9}$")) throw new ProblemException("Type a whole number to start from.");
            Entry bad = JobRules.BadName(prefix + start);
            if (bad != null) throw new ProblemException(bad.Reason);
            return Enumerable.Range(0, count).Select(i => Entry.Change(prefix + (long.Parse(start) + i).ToString("D" + start.Length)));
        }
    }
}
