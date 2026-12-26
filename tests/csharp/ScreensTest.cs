// Uses the C# starter's ready windows as a person would. Outside Revit: it proves the windows, not Revit.
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Threading;

namespace DbTestAddin
{
    /// <summary>Stands in for the starter's Compat.cs, which needs Revit.</summary>
    public static class Compat
    {
        public static bool Dark;
        public static bool IsDarkTheme() { return Dark; }
    }

    public static class ScreensTest
    {
        private static readonly List<string> Failures = new List<string>();
        private static string _pictures;

        [STAThread]
        public static int Main(string[] args)
        {
            if (args.Length > 0) Directory.CreateDirectory(_pictures = Path.GetFullPath(args[0]));
            Pick();
            Run();
            Result();
            JobRun();
            foreach (string line in Failures) Console.WriteLine("FAILED: " + line);
            if (Failures.Count == 0) Console.WriteLine("all C# windows passed on .NET " + Environment.Version);
            return Failures.Count == 0 ? 0 : 1;
        }

        private static void Pick()
        {
            Func<List<PickRow>> views = () =>
            {
                var rows = Enumerable.Range(1, 30).Select(i => new PickRow("Level " + i + " - Floor Plan", i, "1:100",
                    i < 5, i == 2 ? "Already on A-102" : null)).ToList();
                rows.AddRange("ABCDE".Select(c => new PickRow("Section " + c, c, "1:50")));
                return rows;
            };

            During(w => { Picture(w, "csharp-picklist-light"); Click(w, "cancel_btn"); });
            Check(Choose(views()) == null, "pick: Cancel returned a choice");

            During(w =>
            {
                Click(w, "none_btn");
                Check(!Part<Button>(w, "ok_btn").IsEnabled, "pick: the button is on with nothing ticked");
                Part<TextBox>(w, "search_tb").Text = "SECTION 1:50";
                Settle(w);
                Check(Part<ListBox>(w, "rows_lb").Items.Count == 5, "pick: the search shows the wrong rows");
                Click(w, "all_btn");
                Part<TextBox>(w, "search_tb").Text = "level";
                Settle(w);
                Check(Part<TextBlock>(w, "status_tb").Text.Contains("5 not shown"), "pick: hidden ticks are not reported");
                List<CheckBox> boxes = Inside<CheckBox>(Part<ListBox>(w, "rows_lb")).ToList();
                Check(boxes.Count > 1 && !boxes[1].IsEnabled, "pick: a view on another sheet can be ticked");
                boxes[0].IsChecked = true;                  // a click changes the box, then raises Click
                boxes[0].RaiseEvent(new RoutedEventArgs(ButtonBase.ClickEvent));
                Settle(w);
                Check((string)Part<Button>(w, "ok_btn").Content == "Place 6 views", "pick: the button does not count");
                Click(w, "ok_btn");
            });
            IList<PickRow> chosen = Choose(views());
            Check(chosen != null && string.Join(" ", chosen.Select(r => r.Value)) == "1 A B C D E", "pick: wrong rows returned");
        }

        private static IList<PickRow> Choose(IList<PickRow> rows)
        {
            return PickList.Choose(IntPtr.Zero, "Which views go on sheet A-101?", rows, "Place", "view");
        }

        private static void Run()
        {
            var done = new List<int>();
            Check(Progress.Run(IntPtr.Zero, "Updating doors", new[] { 1, 2, 3 }, done.Add, "door") && done.Count == 3 && Open() == null,
                  "progress: a short job failed or opened a window");

            // 1.2 seconds go by before item 1, so the window opens and stays for the rest.
            Func<Action<Window>, KeyValuePair<bool, int>> job = act =>
            {
                int count = 0;
                bool all = Progress.Run(IntPtr.Zero, "Updating doors", Enumerable.Range(0, 60).ToList(), i =>
                {
                    Thread.Sleep(i == 0 ? 1200 : 10);
                    if (i == 40) act(Open());
                    count++;
                }, "door");
                Check(Open() == null, "progress: the window stayed open");
                return new KeyValuePair<bool, int>(all, count);
            };

            KeyValuePair<bool, int> full = job(w =>
            {
                Check(w != null && w.IsVisible, "progress: no window during the work");
                Check(Part<TextBlock>(w, "count_tb").Text.EndsWith("of 60 doors"), "progress: the count is wrong");
                Picture(w, "csharp-progress-light");
            });
            Check(full.Key && full.Value == 60, "progress: a full run did not do every item");
            foreach (Action<Window> stop in new Action<Window>[] { w => Click(w, "cancel_btn"), w => w.Close() })
            {
                KeyValuePair<bool, int> part = job(stop);
                Check(!part.Key && part.Value == 41, "progress: Cancel did not stop after the current item: " + part.Value);
            }
            try
            {
                job(w => { throw new InvalidOperationException("no such type"); });
                Failures.Add("progress: an error in the work was swallowed");
            }
            catch (InvalidOperationException) { Check(Open() == null, "progress: the window stayed open after an error"); }
        }

        private static void Result()
        {
            var rows = new List<ResultRow>
            {
                new ResultRow("Door 1", "Already '60 min'", 1), new ResultRow("Door 2", "Owned by another user", 2),
                new ResultRow("Door 3", "Owned by another user", 3), new ResultRow("Door 4", "No 'Fire Rating' parameter")
            };
            string headline = Results.Headline(39, 4, "door");
            Check(headline == "Changed 39 doors. Skipped 4.", "result: the sentence is wrong: " + headline);
            Check(Results.TableText(rows.Take(2)) == "Door 1\tAlready '60 min'\r\nDoor 2\tOwned by another user", "result: the copied text is wrong");

            During(w =>
            {
                Check(Part<TextBlock>(w, "reasons_tb").Text.StartsWith("2 - Owned by another user\n1 - Already"), "result: reasons not grouped");
                Check((string)Part<Button>(w, "select_btn").Content == "Select 3 doors in Revit", "result: the button does not count");
                Click(w, "copy_btn");
                Click(w, "select_btn");
            });
            Check(Show(headline, rows) == "2 3 1", "result: wrong rows returned");

            During(w =>
            {
                Part<ListBox>(w, "rows_lb").SelectedItems.Add(rows[2]);
                Settle(w);
                Click(w, "select_btn");
            });
            Check(Show(headline, rows) == "3", "result: the marked row was not returned");

            Compat.Dark = true;
            During(w => { Picture(w, "csharp-result-dark"); Click(w, "close_btn"); });
            Check(Show(headline, rows) == "", "result: Close selected something");
            During(w =>
            {
                Check(!Part<ListBox>(w, "rows_lb").IsVisible && w.ActualHeight < 220, "result: an empty list takes space");
                Click(w, "close_btn");
            });
            Show("Changed 39 doors. Skipped 0.", new List<ResultRow>());
        }

        private static void JobRun()
        {
            Func<IEnumerable<Entry>, string> words = all => string.Join(" | ", all.Select(e => e.New ?? e.Reason ?? "same"));
            Func<string[], string[], string> settle = (old, made) => words(JobPlan.Settle(old, new string[old.Length],
                made.Select(Entry.Change).ToList(), old.Select(o => "plan").ToList(), new[] { new KeyValuePair<string, string>("plan", "Used") }));
            Check(settle(new[] { "a", "b" }, new[] { "b", "a" }) == "b | a", "job: a swap of names is refused");
            Check(settle(new[] { "a", "b" }, new[] { "x", "X" }) == "'x' is already used | 'X' is already used", "job: two equal names pass");
            Check(settle(new[] { "a", "b" }, new[] { "used", "b" }) == "'used' is already used | same", "job: a used name passes");
            Check(words(JobPlan.Settle(new[] { "1", "2", "3" }, new[] { null, "Owned by Ana", null },
                new[] { Entry.Change("D-1"), Entry.Change("D-2") })) == "D-1 | Owned by Ana | D-2", "job: a blocked item takes a number");
            Check(JobPlan.NamesInTheWay(new[] { "a", "b", "c" }, new[] { Entry.Change("b"), Entry.Change("x"), Entry.Change("C") },
                new[] { "1", "1", "1" }).SequenceEqual(new[] { 1 }), "job: the wrong items get a temporary name");

            Check(string.Join(" ", new[] { "A-10", "B-1", "a-2", "A-002b", "A" }.OrderBy(s => s, NaturalOrder.Instance)) == "A a-2 A-002b A-10 B-1",
                  "job: A-10 is sorted before A-2");
            try
            {
                JobPlan.AllOrNothing(new[] { Entry.Change("x"), Entry.Skip("taken") }, new[] { "One", "Two" });
                Failures.Add("job: a skipped item passes an all or nothing run");
            }
            catch (ProblemException problem) { Check(problem.Message.StartsWith("Two: taken."), "job: says " + problem.Message); }

            string folder = Path.Combine(Path.GetTempPath(), "db-job-test-" + Guid.NewGuid().ToString("N"));
            string[] names = Enumerable.Range(1, 24).Select(i => "Level " + i + " - Working").Concat(new[] { "{3D}" }).ToArray();
            JobInput[] inputs =
            {
                new TextInput("find", "Find", "Working"), new TextInput("replace", "Replace with", "Issued"),
                new ChoiceInput("kind", "View type", new[] { new KeyValuePair<string, object>("Floor plans", 1), new KeyValuePair<string, object>("Sections", 2) }),
                new CheckInput("case", "Match case", true)
            };
            object kind = null;
            Func<IList<Entry>> ask = () => JobWindow.Ask(IntPtr.Zero, "Rename Views", names, names, values =>
            {
                kind = values.Choice("kind");
                if (values.Text("find") == "?") throw new ProblemException("Type another text.");
                return JobPlan.Settle(names, new string[25], names.Select(n => n == "{3D}" ? Entry.Skip("has a bad character") :
                    values.Text("find") == "" ? Entry.Same : Entry.Change(n.Replace(values.Text("find"), values.Text("replace")))).ToList());
            }, inputs, "Rename", "view", null, new Remembered("Rename / Views", folder));

            Compat.Dark = false;
            During(w =>
            {
                Picture(w, "csharp-job-light");
                Check((string)Part<Button>(w, "ok_btn").Content == "Rename 24 views", "job: the button does not count");
                Check(((PreviewRow)Part<ListBox>(w, "preview_lb").Items[24]).After.StartsWith("Skipped"), "job: the skipped view is not last");
                TextBox find = Inside<TextBox>(w).First(b => b.Name == "input_find");
                find.Text = "?";
                Check(!Part<Button>(w, "ok_btn").IsEnabled && Part<TextBlock>(w, "summary_tb").Text == "Type another text.", "job: a bad input is not shown");
                find.Text = "Level 1 ";
                Check(Part<TextBlock>(w, "summary_tb").Text == "1 view will change. 1 skipped. 23 stay the same.", "job: wrong summary");
                Inside<ComboBox>(w).First().SelectedIndex = 1;
                Click(w, "ok_btn");
            });
            IList<Entry> accepted = ask();
            Check(accepted != null && accepted[0].New == "Issued- Working" && 2.Equals(kind), "job: OK did not return the plan");
            During(w =>
            {
                Check(Inside<TextBox>(w).First(b => b.Name == "input_find").Text == "Level 1 " && Inside<ComboBox>(w).First().SelectedIndex == 1,
                      "job: the inputs were not remembered");
                Click(w, "cancel_btn");
            });
            Check(ask() == null, "job: Cancel returned a plan");
            Directory.Delete(folder, true);
        }

        private static string Show(string headline, List<ResultRow> rows)
        {
            return string.Join(" ", Results.Show(IntPtr.Zero, "Set Fire Rating", headline, rows, "door",
                                                 note: "One Ctrl+Z undoes this whole change.").Select(r => r.Value));
        }

        // ---- the person ---------------------------------------------------------------------------
        /// <summary>What to do with the next window, once it is open and drawn. The window always closes.</summary>
        private static void During(Action<Window> act)
        {
            Dispatcher.CurrentDispatcher.BeginInvoke(DispatcherPriority.ApplicationIdle, new Action(delegate
            {
                Window window = Open();
                try { act(window); }
                catch (Exception e) { Failures.Add(e.ToString()); }
                if (window != null && window.IsVisible) { Failures.Add("a window had to be closed by the test"); window.Close(); }
            }));
        }

        private static Window Open()
        {
            return PresentationSource.CurrentSources.Cast<PresentationSource>().Select(s => s.RootVisual).OfType<Window>().FirstOrDefault();
        }

        private static T Part<T>(Window window, string name) { return (T)window.FindName(name); }

        private static void Click(Window window, string name)
        {
            var button = Part<Button>(window, name);
            Check(button.IsEnabled, "clicked a button that is off: " + button.Content);
            button.RaiseEvent(new RoutedEventArgs(ButtonBase.ClickEvent));
            // A raised event does not run IsCancel, which only a real click or Esc does.
            if (button.IsCancel && window.IsVisible) window.Close();
        }

        private static void Settle(Window window)
        {
            window.UpdateLayout();
            window.Dispatcher.Invoke(DispatcherPriority.ApplicationIdle, new Action(delegate { }));
        }

        private static IEnumerable<T> Inside<T>(DependencyObject root) where T : DependencyObject
        {
            for (int i = 0; i < VisualTreeHelper.GetChildrenCount(root); i++)
            {
                DependencyObject child = VisualTreeHelper.GetChild(root, i);
                if (child is T) yield return (T)child;
                foreach (T found in Inside<T>(child)) yield return found;
            }
        }

        private static void Picture(Window window, string name)
        {
            if (_pictures == null) return;
            Settle(window);
            var root = (FrameworkElement)VisualTreeHelper.GetChild(window, 0);
            var bitmap = new RenderTargetBitmap((int)(root.ActualWidth * 2), (int)(root.ActualHeight * 2), 192, 192, PixelFormats.Pbgra32);
            bitmap.Render(root);
            var encoder = new PngBitmapEncoder();
            encoder.Frames.Add(BitmapFrame.Create(bitmap));
            using (var stream = File.Create(Path.Combine(_pictures, name + ".png"))) encoder.Save(stream);
        }

        private static void Check(bool good, string message) { if (!good) Failures.Add(message); }
    }
}
