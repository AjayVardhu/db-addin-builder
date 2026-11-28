// The one place where Revit years differ. Call these from everywhere else; do not put #if in commands.
// PRE2022 = Revit 2021. PRE2024 = Revit 2021, 2022, 2023. Both come from the project file.
using Autodesk.Revit.DB;
using Autodesk.Revit.UI;

namespace DbStarter
{
    public static class Compat
    {
        /// <summary>Element id as a number, in any Revit year.</summary>
        public static long IdValue(this ElementId id)
        {
#if PRE2024
            return id.IntegerValue;
#else
            return id.Value;
#endif
        }

        /// <summary>True when Revit shows its dark theme (Revit 2024 and later).</summary>
        public static bool IsDarkTheme()
        {
#if PRE2024
            return false;
#else
            return UIThemeManager.CurrentTheme == UITheme.Dark;
#endif
        }
    }
}
