// The plan and the window behind Job.cs: inputs, a preview that follows every key press, and a button
// that counts. No Revit call is made here, so all of it runs in a test outside Revit.
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;

namespace DbStarter
{
    /// <summary>What happens to one item: a new text, nothing (Same), or it is skipped with a reason.</summary>
    public sealed class Entry
    {
        public static readonly Entry Same = new Entry();
        public string New { get; private set; }
        public string Reason { get; private set; }
        public bool IsChange { get { return New != null; } }
        public bool IsSkip { get { return Reason != null; } }
        public static Entry Change(string text) { return new Entry { New = text ?? "" }; }
        public static Entry Skip(string reason) { return new Entry { Reason = reason }; }
    }

    /// <summary>Throw it in Plan when an input makes no sense. The window shows the text and the button stays off.</summary>
    public class ProblemException : Exception
    {
        public ProblemException(string message) : base(message) { }
    }

    public abstract class JobInput
    {
        protected JobInput(string key, string label) { Key = key; Label = label; }
        public string Key { get; private set; }
        public string Label { get; private set; }
    }

    public class TextInput : JobInput
    {
        public TextInput(string key, string label, string start = "") : base(key, label) { Start = start; }
        public string Start { get; private set; }
    }

    public class CheckInput : JobInput
    {
        public CheckInput(string key, string label, bool start = false) : base(key, label) { Start = start; }
        public bool Start { get; private set; }
    }

    /// <summary>A drop-down list of (text, value). It starts on the first option, later on the last one used.</summary>
    public class ChoiceInput : JobInput
    {
        public ChoiceInput(string key, string label, IList<KeyValuePair<string, object>> options) : base(key, label) { Options = options; }
        public IList<KeyValuePair<string, object>> Options { get; private set; }
    }

    /// <summary>What the user filled in.</summary>
    public class JobValues
    {
        private readonly IDictionary<string, object> _values;
        public JobValues(IDictionary<string, object> values) { _values = values; }
        public string Text(string key) { return (string)_values[key]; }
        public bool On(string key) { return (bool)_values[key]; }
        public object Choice(string key) { return _values[key]; }
    }

    /// <summary>The checks every plan needs.</summary>
    public static class JobPlan
    {
        /// <summary>
        /// Puts the blocked items back between the planned ones, drops changes that change nothing and, with
        /// groups, skips names that are already used in the same group. others: names of elements not in the job.
        /// </summary>
        public static IList<Entry> Settle(IList<string> old, IList<string> blocked, IList<Entry> planned,
                                          IList<string> groups = null, IEnumerable<KeyValuePair<string, string>> others = null)
        {
            if (planned.Count != blocked.Count(reason => reason == null))
                throw new InvalidOperationException("Plan must return one entry for each item it was given.");
            var result = new List<Entry>();
            int next = 0;
            for (int i = 0; i < old.Count; i++)
            {
                Entry entry = blocked[i] != null ? Entry.Skip(blocked[i]) : planned[next++] ?? Entry.Same;
                result.Add(entry.IsChange && entry.New == old[i] ? Entry.Same : entry);
            }
            if (groups == null) return result;

            var outside = new HashSet<string>((others ?? new KeyValuePair<string, string>[0]).Select(o => Fold(o.Key, o.Value)));
            while (true)                    // a skipped item keeps its name, which can block another one
            {
                var final = new Dictionary<string, int>();
                for (int i = 0; i < old.Count; i++)
                {
                    string name = Fold(groups[i], result[i].New ?? old[i]);
                    int count;
                    final.TryGetValue(name, out count);
                    final[name] = count + 1;
                }
                List<int> clash = Enumerable.Range(0, old.Count).Where(i => result[i].IsChange &&
                    (final[Fold(groups[i], result[i].New)] > 1 || outside.Contains(Fold(groups[i], result[i].New)))).ToList();
                if (clash.Count == 0) return result;
                foreach (int i in clash) result[i] = Entry.Skip("'" + result[i].New + "' is already used");
            }
        }

        /// <summary>For a run that changes everything or nothing: one skipped item keeps the button off.</summary>
        public static IList<Entry> AllOrNothing(IList<Entry> entries, IList<string> names)
        {
            for (int i = 0; i < entries.Count; i++)
                if (entries[i].IsSkip) throw new ProblemException(names[i] + ": " + entries[i].Reason + ". Nothing can be changed until this is solved.");
            return entries;
        }

        /// <summary>The items whose present name another item is about to take: they need a temporary name first.</summary>
        public static ISet<int> NamesInTheWay(IList<string> old, IList<Entry> entries, IList<string> groups)
        {
            var wanted = new Dictionary<string, List<int>>();
            for (int i = 0; i < old.Count; i++)
            {
                if (!entries[i].IsChange) continue;
                string name = Fold(groups[i], entries[i].New);
                if (!wanted.ContainsKey(name)) wanted[name] = new List<int>();
                wanted[name].Add(i);
            }
            return new HashSet<int>(Enumerable.Range(0, old.Count).Where(i => entries[i].IsChange &&
                wanted.ContainsKey(Fold(groups[i], old[i])) && wanted[Fold(groups[i], old[i])].Any(other => other != i)));
        }

        /// <summary>"12 views will change. 3 skipped. 5 stay the same."</summary>
        public static string Summary(IList<Entry> entries, string noun, string plural = null)
        {
            int changes = entries.Count(e => e.IsChange), skips = entries.Count(e => e.IsSkip);
            int same = entries.Count - changes - skips;
            return Screens.Count(changes, noun, plural) + " will change." + (skips > 0 ? " " + skips + " skipped." : "") +
                   (same > 0 ? " " + same + (same == 1 ? " stays" : " stay") + " the same." : "");
        }

        private static string Fold(string group, string name) { return group + "\n" + (name ?? "").Trim().ToLowerInvariant(); }
    }

    /// <summary>Sorts A-2 before A-10: runs of digits are compared as numbers, the rest as text.</summary>
    public class NaturalOrder : IComparer<string>
    {
        public static readonly NaturalOrder Instance = new NaturalOrder();

        public int Compare(string a, string b)
        {
            string[] x = Regex.Split(a ?? "", "([0-9]+)"), y = Regex.Split(b ?? "", "([0-9]+)");
            for (int i = 0; i < Math.Min(x.Length, y.Length); i++)          // the odd parts are the digit runs
            {
                string m = i % 2 == 1 ? x[i].TrimStart('0') : x[i], n = i % 2 == 1 ? y[i].TrimStart('0') : y[i];
                int result = i % 2 == 1 && m.Length != n.Length ? m.Length.CompareTo(n.Length)
                    : string.Compare(m, n, StringComparison.OrdinalIgnoreCase);
                if (result != 0) return result;
            }
            return x.Length != y.Length ? x.Length.CompareTo(y.Length) : string.CompareOrdinal(a, b);
        }
    }

    /// <summary>One line of the preview.</summary>
    public class PreviewRow
    {
        public PreviewRow(string name, string before, string after)
        {
            Name = name;
            Before = string.IsNullOrEmpty(before) ? "(empty)" : before;
            After = string.IsNullOrEmpty(after) ? "(empty)" : after;
        }

        public string Name { get; private set; }
        public string Before { get; private set; }
        public string After { get; private set; }
    }

    public static class JobWindow
    {
        /// <summary>
        /// Shows the inputs and the preview. check turns the inputs into one entry per item; it runs on every
        /// key press. Returns the accepted entries, or null when the user backs out.
        /// </summary>
        public static IList<Entry> Ask(IntPtr owner, string title, IList<string> names, IList<string> old,
                                       Func<JobValues, IList<Entry>> check, IList<JobInput> inputs, string verb,
                                       string noun = "element", string plural = null, Remembered memory = null)
        {
            Window window = Screens.Load("Job.xaml", owner, title);
            var panel = Screens.Part<StackPanel>(window, "inputs_sp");
            var summary = Screens.Part<TextBlock>(window, "summary_tb");
            var preview = Screens.Part<ListBox>(window, "preview_lb");
            var ok = Screens.Part<Button>(window, "ok_btn");
            Screens.Part<TextBlock>(window, "name_head_tb").Text = noun.Substring(0, 1).ToUpper() + noun.Substring(1);
            Screens.Part<TextBlock>(window, "title_tb").Text = title + ": " + Screens.Count(names.Count, noun, plural);
            var read = new Dictionary<string, Func<object>>();       // the value of each input
            var save = new Dictionary<string, Func<string>>();       // the same as text, for next time
            IList<Entry> entries = new List<Entry>(), accepted = null;

            Action refresh = delegate
            {
                try
                {
                    entries = check(new JobValues(read.ToDictionary(r => r.Key, r => r.Value())));
                    summary.Text = JobPlan.Summary(entries, noun, plural);
                }
                catch (ProblemException problem)
                {
                    entries = new List<Entry>();
                    summary.Text = problem.Message;
                }
                int count = entries.Count(e => e.IsChange);
                var rows = new List<PreviewRow>();                   // changes first, then the skipped ones
                for (int i = 0; i < entries.Count; i++)
                    if (entries[i].IsChange) rows.Add(new PreviewRow(names[i], old[i], entries[i].New));
                for (int i = 0; i < entries.Count; i++)
                    if (entries[i].IsSkip) rows.Add(new PreviewRow(names[i], old[i], "Skipped: " + entries[i].Reason));
                preview.ItemsSource = rows;
                ok.Content = count > 0 ? verb + " " + Screens.Count(count, noun, plural) : verb;
                ok.IsEnabled = count > 0;
            };

            Control first = null;
            foreach (JobInput input in inputs)
            {
                string saved = memory == null ? null : memory.Get(input.Key);
                Control control;
                var check1 = input as CheckInput;
                var choice = input as ChoiceInput;
                if (check1 != null)
                {
                    var box = new CheckBox { Content = input.Label, IsChecked = saved == null ? check1.Start : saved == "True" };
                    box.Click += delegate { refresh(); };
                    read[input.Key] = () => box.IsChecked == true;
                    save[input.Key] = () => (box.IsChecked == true).ToString();
                    control = box;
                }
                else
                {
                    var label = new Label { Content = input.Label, Padding = new Thickness(0), Margin = new Thickness(0, 0, 0, 4) };
                    panel.Children.Add(label);
                    if (choice != null)
                    {
                        var box = new ComboBox { ItemsSource = choice.Options.Select(o => o.Key).ToList() };
                        box.SelectedIndex = Math.Max(0, choice.Options.Select(o => o.Key).ToList().IndexOf(saved));
                        box.SelectionChanged += delegate { refresh(); };
                        read[input.Key] = () => box.SelectedIndex < 0 ? null : choice.Options[box.SelectedIndex].Value;
                        save[input.Key] = () => (string)box.SelectedItem;
                        control = box;
                    }
                    else
                    {
                        var box = new TextBox { Text = saved ?? ((TextInput)input).Start };
                        box.TextChanged += delegate { refresh(); };
                        read[input.Key] = () => box.Text;
                        save[input.Key] = () => box.Text;
                        control = box;
                    }
                    label.Target = control;
                    AutomationProperties.SetLabeledBy(control, label);
                }
                control.Margin = new Thickness(0, 0, 0, 12);
                control.Name = "input_" + input.Key;
                panel.Children.Add(control);
                first = first ?? control;
            }
            if (inputs.Count == 0) panel.Visibility = Visibility.Collapsed;

            ok.Click += delegate
            {
                if (memory != null) memory.Save(save.ToDictionary(s => s.Key, s => s.Value()));
                accepted = entries;
                window.Close();
            };
            refresh();
            (first ?? ok).Focus();
            window.ShowDialog();
            return accepted;
        }
    }

    /// <summary>
    /// Last-used inputs of one tool, per user, in %APPDATA%. Never project data. A missing or damaged file
    /// gives the start values, and a failed save never stops the tool.
    /// </summary>
    public class Remembered
    {
        private readonly string _path;
        private readonly Dictionary<string, string> _values = new Dictionary<string, string>();

        public Remembered(string tool, string folder = null)
        {
            string safe = new string(tool.Select(c => char.IsLetterOrDigit(c) ? c : '_').ToArray());
            folder = folder ?? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "DbStarter");
            _path = Path.Combine(folder, safe + ".settings.txt");
            try
            {
                if (!File.Exists(_path)) return;
                foreach (string line in File.ReadAllLines(_path, Encoding.UTF8))
                {
                    int at = line.IndexOf('=');
                    if (at > 0) _values[line.Substring(0, at)] = Uri.UnescapeDataString(line.Substring(at + 1));
                }
            }
            catch (Exception e) when (e is IOException || e is UnauthorizedAccessException || e is UriFormatException) { }
        }

        public string Get(string key)
        {
            string value;
            return _values.TryGetValue(key, out value) ? value : null;
        }

        public void Save(IDictionary<string, string> values)
        {
            foreach (KeyValuePair<string, string> pair in values) _values[pair.Key] = pair.Value;
            try
            {
                Directory.CreateDirectory(Path.GetDirectoryName(_path));
                File.WriteAllLines(_path, _values.Select(v => v.Key + "=" + Uri.EscapeDataString(v.Value ?? "")), Encoding.UTF8);
            }
            catch (Exception e) when (e is IOException || e is UnauthorizedAccessException) { }
        }
    }
}
