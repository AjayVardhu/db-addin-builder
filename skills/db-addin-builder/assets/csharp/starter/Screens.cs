// Three windows most tools need, with one call each:
//   PickList.Choose    a searchable tick list: sheets, views, types, families
//   Progress.Run       one job on many elements, with a count and Cancel
//   Results.Show       what changed, what did not and why, with a way to select it
// The layouts are the .xaml files in the Screens folder, the look is Theme.xaml. No Revit call is made
// here: "owner" is commandData.Application.MainWindowHandle, so each window belongs to Revit and is modal.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Input;
using System.Windows.Interop;
using System.Windows.Markup;
using System.Windows.Threading;

namespace DbStarter
{
    /// <summary>One line of the tick list. note: why it cannot be chosen (null when it can).</summary>
    public class PickRow
    {
        public PickRow(string name, object value, string detail = "", bool ticked = false, string note = null)
        {
            Name = name;
            Value = value;
            CanTick = note == null;
            Detail = note ?? detail;
            Ticked = ticked && CanTick;
        }

        public string Name { get; private set; }
        public object Value { get; private set; }
        public string Detail { get; private set; }
        public bool CanTick { get; private set; }
        public bool Ticked { get; set; }
    }

    public static class PickList
    {
        /// <summary>
        /// Returns the ticked rows in the order given, or null when the user backs out. Open it before the
        /// transaction.  PickList.Choose(owner, "Which views go on sheet A-101?", rows, "Place", "view")
        /// </summary>
        public static IList<PickRow> Choose(IntPtr owner, string title, IList<PickRow> rows,
                                            string verb = "Use", string noun = "element", string plural = null)
        {
            Window window = Screens.Load("PickList.xaml", owner, verb + " " + (plural ?? noun + "s"));
            var search = Screens.Part<TextBox>(window, "search_tb");
            var list = Screens.Part<ListBox>(window, "rows_lb");
            var status = Screens.Part<TextBlock>(window, "status_tb");
            var ok = Screens.Part<Button>(window, "ok_btn");
            Screens.Part<TextBlock>(window, "title_tb").Text = title;
            IList<PickRow> shown = rows;
            bool accepted = false;

            Action refresh = delegate
            {
                list.Items.Refresh();
                int count = rows.Count(r => r.Ticked);
                int hidden = count - shown.Count(r => r.Ticked);
                status.Text = count + " of " + rows.Count + " ticked" +
                              (hidden > 0 ? " (" + hidden + " not shown by this search)" : "");
                ok.Content = count > 0 ? verb + " " + Screens.Count(count, noun, plural) : verb;
                ok.IsEnabled = count > 0;
            };
            Action<IEnumerable<PickRow>, bool> tick = (some, on) =>
            {
                foreach (PickRow row in some) if (row.CanTick) row.Ticked = on;
                refresh();
            };

            search.TextChanged += delegate
            {
                shown = rows.Where(r => Matches(r, search.Text)).ToList();
                list.ItemsSource = shown;
                refresh();
            };
            list.AddHandler(ButtonBase.ClickEvent, new RoutedEventHandler(delegate { refresh(); }));   // the box has changed its row
            list.PreviewKeyDown += (sender, e) =>
            {
                if (e.Key != Key.Space) return;                 // Space ticks the selected rows
                List<PickRow> chosen = list.SelectedItems.Cast<PickRow>().Where(r => r.CanTick).ToList();
                tick(chosen, !chosen.All(r => r.Ticked));
                e.Handled = true;
            };
            Screens.Part<Button>(window, "all_btn").Click += delegate { tick(shown, true); };      // only what the search shows
            Screens.Part<Button>(window, "none_btn").Click += delegate { tick(shown, false); };
            ok.Click += delegate { accepted = true; window.Close(); };

            list.ItemsSource = shown;
            refresh();
            search.Focus();
            window.ShowDialog();
            return accepted ? rows.Where(r => r.Ticked).ToList() : null;
        }

        /// <summary>True when every word of the search is somewhere in the row, in any order and case.</summary>
        public static bool Matches(PickRow row, string search)
        {
            string line = row.Name + " " + row.Detail;
            return search.Split(new char[0], StringSplitOptions.RemoveEmptyEntries)
                         .All(word => line.IndexOf(word, StringComparison.CurrentCultureIgnoreCase) >= 0);
        }
    }

    public static class Progress
    {
        /// <summary>
        /// Calls work for every item. True: all done. False: the user cancelled, so roll back. Start the
        /// transaction before it and end it after it; an error in the work comes out of Run (card 6).
        /// The first second runs with no window, so a short job never flashes one.
        /// note: what Cancel leaves behind. For a job that only reads: "The model is not changed."
        /// </summary>
        public static bool Run<T>(IntPtr owner, string title, IList<T> items, Action<T> work, string noun = "element",
                                  string plural = null, string note = "Cancel undoes what was done so far.")
        {
            int done = 0;
            Stopwatch clock = Stopwatch.StartNew();
            while (done < items.Count && clock.ElapsedMilliseconds < 1000) work(items[done++]);
            if (done == items.Count) return true;

            Window window = Screens.Load("Progress.xaml", owner, title);
            var bar = Screens.Part<ProgressBar>(window, "bar");
            var count = Screens.Part<TextBlock>(window, "count_tb");
            var cancel = Screens.Part<Button>(window, "cancel_btn");
            Screens.Part<TextBlock>(window, "title_tb").Text = title;
            Screens.Part<TextBlock>(window, "note_tb").Text = note;
            bar.Maximum = items.Count;
            bool running = true, cancelled = false;
            System.Runtime.ExceptionServices.ExceptionDispatchInfo error = null;

            Action paint = delegate
            {
                bar.Value = done;
                count.Text = done.ToString("N0") + " of " + items.Count.ToString("N0") + " " +
                             (items.Count == 1 ? noun : plural ?? noun + "s");
            };
            cancel.Click += delegate { window.Close(); };
            window.PreviewKeyDown += (sender, e) => { if (e.Key == Key.Escape) window.Close(); };
            window.Closing += (sender, e) =>                    // Cancel, Esc and the X all come here
            {
                if (!running) return;
                e.Cancel = true;                                // stop after the current element, then close
                cancelled = true;
                cancel.IsEnabled = false;
                cancel.Content = "Stopping...";
            };
            window.ContentRendered += delegate
            {
                try
                {
                    clock.Restart();
                    long next = 0;
                    while (done < items.Count && !cancelled)
                    {
                        if (clock.ElapsedMilliseconds >= next)  // painting for every element would slow the run
                        {
                            paint();
                            window.Dispatcher.Invoke(DispatcherPriority.Background, new Action(delegate { }));
                            next = clock.ElapsedMilliseconds + 100;
                            if (cancelled) break;
                        }
                        work(items[done]);
                        done++;
                    }
                }
                catch (Exception e)                             // thrown again below, when the window has closed
                {
                    error = System.Runtime.ExceptionServices.ExceptionDispatchInfo.Capture(e);
                }
                running = false;
                window.Close();
            };

            paint();
            window.ShowDialog();
            if (error != null) error.Throw();
            return done == items.Count;
        }
    }

    /// <summary>One line of the result. Value: what Show returns for it, usually an ElementId (null: cannot be selected).</summary>
    public class ResultRow
    {
        public ResultRow(string name, string reason, object value = null) { Name = name; Reason = reason; Value = value; }

        public string Name { get; private set; }
        public string Reason { get; private set; }
        public object Value { get; private set; }
    }

    public static class Results
    {
        /// <summary>
        /// Shows a true sentence and the rows behind it, the most common reason first. Returns the rows the
        /// user wants selected in Revit, or an empty list. Open it after the transaction has ended, and
        /// count only what Revit kept (card 2).
        /// </summary>
        public static IList<ResultRow> Show(IntPtr owner, string title, string headline, IEnumerable<ResultRow> rows,
                                            string noun = "element", string plural = null, string note = "")
        {
            var groups = rows.GroupBy(r => r.Reason).OrderByDescending(g => g.Count()).ToList();     // keeps the order of equals
            List<ResultRow> sorted = groups.SelectMany(g => g).ToList();
            IList<ResultRow> chosen = new List<ResultRow>();

            Window window = Screens.Load("Results.xaml", owner, title);
            var list = Screens.Part<ListBox>(window, "rows_lb");
            var reasons = Screens.Part<TextBlock>(window, "reasons_tb");
            var select = Screens.Part<Button>(window, "select_btn");
            var copy = Screens.Part<Button>(window, "copy_btn");
            var close = Screens.Part<Button>(window, "close_btn");
            Screens.Part<TextBlock>(window, "title_tb").Text = headline;
            Screens.Part<TextBlock>(window, "note_tb").Text = note;

            Func<List<ResultRow>> wanted = () =>                // the marked rows, or all when none is marked
                (list.SelectedItems.Count > 0 ? list.SelectedItems.Cast<ResultRow>() : sorted).Where(r => r.Value != null).ToList();
            Action count = delegate
            {
                int ready = wanted().Count;
                select.IsEnabled = ready > 0;
                select.Content = ready > 0 ? "Select " + Screens.Count(ready, noun, plural) + " in Revit" : "Select in Revit";
            };

            if (sorted.Count > 0)
            {
                var lines = groups.Take(4).Select(g => g.Count() + " - " + g.Key).ToList();
                if (groups.Count > 4) lines.Add("and " + Screens.Count(groups.Count - 4, "more reason"));
                reasons.Text = string.Join("\n", lines);
                list.ItemsSource = sorted;
                list.SelectionChanged += delegate { count(); };
                count();
            }
            else                                                // nothing to list: a small window with the sentence
            {
                foreach (UIElement part in new UIElement[] { reasons, Screens.Part<Grid>(window, "list_grid"), select, copy })
                    part.Visibility = Visibility.Collapsed;
                window.MinHeight = 0;
                window.SizeToContent = SizeToContent.Height;
            }

            select.Click += delegate { chosen = wanted(); window.Close(); };
            copy.Click += delegate
            {
                try { Clipboard.SetText(TableText(sorted)); copy.Content = "Copied"; }
                catch (ExternalException) { copy.Content = "Clipboard busy, try again"; }     // another program holds it
            };
            close.Click += delegate { window.Close(); };
            close.Focus();
            window.ShowDialog();
            return chosen;
        }

        /// <summary>"Changed 39 doors. Skipped 3."</summary>
        public static string Headline(int changed, int skipped, string noun = "element", string plural = null, string verb = "Changed")
        {
            if (changed == 0)
                return "Nothing was changed." + (skipped > 0 ? " Skipped " + Screens.Count(skipped, noun, plural) + "." : "");
            return verb + " " + Screens.Count(changed, noun, plural) + ". Skipped " + skipped + ".";
        }

        /// <summary>Tab-separated lines that paste into Excel as two columns.</summary>
        public static string TableText(IEnumerable<ResultRow> rows)
        {
            Func<string, string> cell = text =>
                string.Join(" ", (text ?? "").Split(new char[0], StringSplitOptions.RemoveEmptyEntries));
            return string.Join("\r\n", rows.Select(r => cell(r.Name) + "\t" + cell(r.Reason)));
        }
    }

    /// <summary>What the three windows share.</summary>
    internal static class Screens
    {
        /// <summary>Reads a layout stored in this DLL, gives it the theme and makes Revit its owner.</summary>
        public static Window Load(string file, IntPtr owner, string title)
        {
            using (Stream stream = Assembly.GetExecutingAssembly().GetManifestResourceStream(file))
            {
                var window = (Window)XamlReader.Load(stream);
                window.Title = title;
                if (owner != IntPtr.Zero) new WindowInteropHelper(window).Owner = owner;
                Theme.Apply(window);
                return window;
            }
        }

        public static T Part<T>(Window window, string name) where T : class { return (T)window.FindName(name); }

        /// <summary>1 -> "1 door", 42 -> "42 doors".</summary>
        public static string Count(int count, string noun, string plural = null)
        {
            return count + " " + (count == 1 ? noun : plural ?? noun + "s");
        }
    }
}
