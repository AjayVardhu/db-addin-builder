// Runs DbCsv outside Revit. Used by the "csv" job in .github/workflows/checks.yml.
//   dotnet run --project tests/csharp/CsvTest.csproj -f net48     (Revit 2021-2024)
//   dotnet run --project tests/csharp/CsvTest.csproj -f net8.0    (Revit 2025 and later)
// Optional argument: a file written by lib/dbcsv.py, to check both helpers read each other's files.
using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using Db;

public static class CsvTest
{
    static int failures;

    static void Check(string name, bool ok)
    {
        Console.WriteLine((ok ? "PASS  " : "FAIL  ") + name);
        if (!ok) failures++;
    }

    static bool Same(List<string[]> a, List<string[]> b)
    {
        if (a.Count != b.Count) return false;
        for (int i = 0; i < a.Count; i++)
        {
            if (a[i].Length != b[i].Length) return false;
            for (int j = 0; j < a[i].Length; j++)
                if (a[i][j] != b[i][j]) return false;
        }
        return true;
    }

    public static int Main(string[] args)
    {
        string path = Path.Combine(Path.GetTempPath(), "dbcsv_test_" + Guid.NewGuid().ToString("N") + ".csv");
        var rows = new List<string[]>
        {
            new[] { "UniqueId", "Mark", "Comments", "Width" },
            new[] { "a-1", "001", "Tür, \"A\"\nline2\n\nline4 日本", "900.5" },
            new[] { "a-2", "", "=1+1", "354021" },
            new[] { "a-3", "x;y", "tab\there", " padded " },
        };
        var asLists = new List<IList<string>>();
        foreach (string[] row in rows) asLists.Add(row);

        DbCsv.Write(path, asLists);
        byte[] raw = File.ReadAllBytes(path);
        Check("file starts with the UTF-8 mark", raw.Length > 3 && raw[0] == 0xEF && raw[1] == 0xBB && raw[2] == 0xBF);
        Check("round trip keeps every cell, including blank lines inside a cell", Same(DbCsv.Read(path), rows));

        File.WriteAllBytes(path, new UTF8Encoding(false).GetBytes("UniqueId;Mark;H\r\na-1;D1;2,5\r\n;;\r\n"));
        List<string[]> semi = DbCsv.Read(path);
        Check("semicolon file from a decimal-comma Excel", semi.Count == 2 && semi[1].Length == 3 && semi[1][2] == "2,5");

        File.WriteAllBytes(path, new byte[] { 0x49, 0x64, 0x0D, 0x0A, 0x54, 0xFC, 0x72, 0x0D, 0x0A });   // "Tür" in Windows-1252
        bool refused = false;
        try { DbCsv.Read(path); } catch (InvalidDataException) { refused = true; }
        Check("a file that is not UTF-8 is refused, not misread", refused);

        File.WriteAllBytes(path, new UTF8Encoding(false).GetBytes("\"a;b;c;d\",Mark,\"x;y\"\r1,2,3\r"));
        List<string[]> quotedHeader = DbCsv.Read(path);
        Check("separators inside quotes do not decide the delimiter; CR-only line ends",
              quotedHeader.Count == 2 && quotedHeader[0].Length == 3 && quotedHeader[0][0] == "a;b;c;d");

        File.WriteAllBytes(path, new UTF8Encoding(false).GetBytes("sep=;\r\nId;Mark\r\n1;A,B\r\n"));
        List<string[]> sep = DbCsv.Read(path);
        Check("Excel's sep= first line", sep.Count == 2 && sep[0][0] == "Id" && sep[1][1] == "A,B");

        File.WriteAllBytes(path, new byte[0]);
        Check("an empty file gives no rows", DbCsv.Read(path).Count == 0);

        Dictionary<string, int> map = DbCsv.ColumnMap(new[] { " Mark", "UniqueId ", "Extra" });
        Check("columns found by header text", map["UniqueId"] == 1 && map["Mark"] == 0 && !map.ContainsKey("Comments"));

        Check("a cell missing from a short row is null, not empty",
              DbCsv.Cell(new[] { "a", "" }, 2) == null && DbCsv.Cell(new[] { "a", "" }, 1) == "");

        File.Delete(path);

        if (args.Length > 0)
        {
            List<string[]> other = DbCsv.Read(args[0]);
            Check("reads a file written by lib/dbcsv.py: " + other.Count + " rows, cell [1][2] has " +
                  other[1][2].Split('\n').Length + " lines", other.Count == 4 && other[1][1] == "001");
        }
        Console.WriteLine(failures == 0 ? "All DbCsv checks passed." : failures + " check(s) FAILED.");
        return failures == 0 ? 0 : 1;
    }
}
