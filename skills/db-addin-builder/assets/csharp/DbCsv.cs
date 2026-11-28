// CSV files that Excel and a Revit add-in can both read. From db.Addin Builder.
//
// No Excel on the machine, no Office interop, no NuGet package: nothing here can clash with
// another add-in. Builds for .NET Framework 4.8 (Revit 2021-2024) and .NET 8 / 10 (Revit 2025+).
// Plain C# 7.3. Copy this file into the add-in project.
//
//     DbCsv.Write(path, rows);                    // rows: lists of text; first row is the header
//     List<string[]> rows = DbCsv.Read(path);     // also reads what Excel saves as "CSV UTF-8"

using System;
using System.Collections.Generic;
using System.IO;
using System.Text;

namespace Db
{
    public static class DbCsv
    {
        public const string NotUtf8 =
            "This file is not saved as UTF-8, so its text cannot be read safely. In Excel choose " +
            "File > Save As and the type 'CSV UTF-8 (Comma delimited)', then try again.";

        /// <summary>
        /// Writes rows as UTF-8 with the mark Excel needs to show every language correctly.
        /// Throws IOException when the file is open in Excel: catch it and ask the user to close the file.
        /// Format measured values (lengths, areas) as text before calling this.
        /// </summary>
        public static void Write(string path, IEnumerable<IList<string>> rows)
        {
            var text = new StringBuilder();
            foreach (IList<string> row in rows)
            {
                for (int i = 0; i < row.Count; i++)
                {
                    if (i > 0) text.Append(',');
                    text.Append(Quote(row[i]));
                }
                text.Append("\r\n");
            }
            File.WriteAllText(path, text.ToString(), new UTF8Encoding(true));
        }

        /// <summary>
        /// Reads a CSV file written by Write or saved by Excel as "CSV UTF-8". Columns may be separated
        /// by a comma, a semicolon or a tab (Excel uses a semicolon where the decimal sign is a comma).
        /// Rows that are completely empty are left out.
        /// Throws InvalidDataException with a message for the user when the file is not UTF-8.
        /// </summary>
        public static List<string[]> Read(string path)
        {
            string text;
            try
            {
                // true: refuse bytes that are not UTF-8 instead of silently replacing letters
                text = new UTF8Encoding(false, true).GetString(File.ReadAllBytes(path));
            }
            catch (DecoderFallbackException)
            {
                throw new InvalidDataException(NotUtf8);
            }
            if (text.Length > 0 && text[0] == '\uFEFF') text = text.Substring(1);
            int end = text.IndexOfAny(new[] { '\r', '\n' });
            string firstLine = (end < 0 ? text : text.Substring(0, end)).Trim();
            if (firstLine.Length == 5 && firstLine.StartsWith("sep=", StringComparison.OrdinalIgnoreCase))
                return Parse(end < 0 ? "" : text.Substring(end), firstLine[4]);     // Excel's own "sep=;" first line
            return Parse(text, FindDelimiter(text));
        }

        /// <summary>Column positions by header text. Never rely on the order Excel left them in.</summary>
        public static Dictionary<string, int> ColumnMap(string[] header)
        {
            var map = new Dictionary<string, int>(StringComparer.Ordinal);
            for (int i = 0; i < header.Length; i++)
            {
                string name = header[i].Trim();
                if (name.Length > 0 && !map.ContainsKey(name)) map[name] = i;
            }
            return map;
        }

        /// <summary>
        /// The text of one cell, or null when the row ends before that column. null means "this row
        /// has no such cell": leave the model value alone. "" means the user cleared the cell.
        /// </summary>
        public static string Cell(string[] row, int index)
        {
            return index >= 0 && index < row.Length ? row[index] : null;
        }

        public static char FindDelimiter(string text)
        {
            int end = text.IndexOfAny(new[] { '\r', '\n' });
            string firstLine = end < 0 ? text : text.Substring(0, end);
            char best = ',';
            int bestCount = Count(firstLine, ',');
            foreach (char candidate in new[] { ';', '\t' })
            {
                int count = Count(firstLine, candidate);
                if (count > bestCount) { best = candidate; bestCount = count; }
            }
            return best;
        }

        public static List<string[]> Parse(string text, char delimiter)
        {
            var rows = new List<string[]>();
            var row = new List<string>();
            var cell = new StringBuilder();
            bool quoted = false;

            for (int i = 0; i < text.Length; i++)
            {
                char c = text[i];
                if (quoted)
                {
                    if (c != '"') cell.Append(c);                         // line breaks inside quotes are kept
                    else if (i + 1 < text.Length && text[i + 1] == '"') { cell.Append('"'); i++; }
                    else quoted = false;
                }
                else if (c == '"' && cell.Length == 0) quoted = true;
                else if (c == delimiter) { row.Add(cell.ToString()); cell.Length = 0; }
                else if (c == '\r' || c == '\n')
                {
                    if (c == '\r' && i + 1 < text.Length && text[i + 1] == '\n') i++;
                    row.Add(cell.ToString()); cell.Length = 0;
                    AddRow(rows, row);
                }
                else cell.Append(c);
            }
            if (cell.Length > 0 || row.Count > 0)
            {
                row.Add(cell.ToString());
                AddRow(rows, row);
            }
            return rows;
        }

        private static void AddRow(List<string[]> rows, List<string> row)
        {
            bool empty = true;
            foreach (string value in row)
                if (value.Trim().Length > 0) { empty = false; break; }
            if (!empty) rows.Add(row.ToArray());
            row.Clear();
        }

        private static string Quote(string value)
        {
            if (string.IsNullOrEmpty(value)) return "";
            bool needed = value.IndexOfAny(new[] { ',', ';', '\t', '"', '\r', '\n' }) >= 0
                          || value[0] == ' ' || value[value.Length - 1] == ' ';
            return needed ? "\"" + value.Replace("\"", "\"\"") + "\"" : value;
        }

        private static int Count(string text, char wanted)
        {
            int count = 0;
            bool quoted = false;                     // separators inside quotes are part of a cell
            foreach (char c in text)
            {
                if (c == '"') quoted = !quoted;
                else if (c == wanted && !quoted) count++;
            }
            return count;
        }
    }
}
