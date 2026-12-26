// Find and replace in view names, with an optional prefix. A complete tool in one call to Job (Job.cs).
// To number, set or copy a value instead: change the items, Old, Plan and Write. For a parameter:
//   Old = e => e.get_Parameter(Mark)?.AsString() ?? "",   Write = (e, text) => e.get_Parameter(Mark)?.Set(text) == true
using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.RegularExpressions;
using Autodesk.Revit.Attributes;
using Autodesk.Revit.DB;
using Autodesk.Revit.UI;

namespace DbStarter
{
    [Transaction(TransactionMode.Manual)]
    public class RenameCommand : IExternalCommand
    {
        public Result Execute(ExternalCommandData commandData, ref string message, ElementSet elements)
        {
            Document doc = commandData.Application.ActiveUIDocument.Document;
            List<View> views = new FilteredElementCollector(doc).OfClass(typeof(View)).Cast<View>().Where(IsView)
                .OrderBy(v => v.ViewType.ToString()).ThenBy(v => v.Name).ToList();

            return new Job<View>("Rename Views", views)
            {
                Noun = "view", Verb = "Rename", Done = "Renamed",
                Choose = "Which views do you want to rename?",
                Detail = v => v.ViewType.ToString(),
                Name = v => v.Name,
                Old = v => v.Name,
                Unique = v => v.ViewType.ToString(),            // two views of one type cannot share a name
                Everyone = views,
                Inputs = new JobInput[]
                {
                    new TextInput("find", "Find"), new TextInput("replace", "Replace with"),
                    new TextInput("prefix", "Prefix (optional)"), new CheckInput("case", "Match case", true)
                },
                Plan = (items, values) => items.Select(v => NewName(v.Name, values)),
                Write = (v, text) => { v.Name = text; return true; }
            }.Run(commandData);
        }

        private static Entry NewName(string name, JobValues values)
        {
            string find = values.Text("find"), prefix = values.Text("prefix"), text = name;
            RegexOptions options = values.On("case") ? RegexOptions.None : RegexOptions.IgnoreCase;
            if (find != "") text = Regex.Replace(name, Regex.Escape(find), m => values.Text("replace"), options);
            if (!text.StartsWith(prefix, StringComparison.Ordinal)) text = prefix + text;
            return text == name ? Entry.Same : JobRules.BadName(text) ?? Entry.Change(text);
        }

        private static bool IsView(View view)
        {
            switch (view.ViewType)
            {
                case ViewType.DrawingSheet: case ViewType.ProjectBrowser: case ViewType.SystemBrowser:
                case ViewType.Internal: case ViewType.Undefined:
                    return false;
            }
            var schedule = view as ViewSchedule;
            return !view.IsTemplate && (schedule == null || !(schedule.IsTitleblockRevisionSchedule || schedule.IsInternalKeynoteSchedule));
        }
    }
}
