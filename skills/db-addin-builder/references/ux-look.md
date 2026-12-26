# The look: current, calm, and at home in Revit

**Status:** The theme (`dbtheme.xaml`, `dbtheme.py`, `Theme.cs`) and the ready windows are drawn by real WPF on GitHub's Windows machines on every push, in light and dark and at 100% to 200%, with IronPython 2.7.12; both palettes are tested for contrast; the C# compiles for Revit 2021 to 2027. Not run in Revit yet. What to take from current design and what to leave is the author's judgment, with the sources below.

Use this when a tool's window should look modern, when someone says "it looks old" or "make it look professional", or when a window is unreadable in Revit's dark theme. For which screen to build, start with references/ux-patterns.md. This page is about how it looks.

## The standard to meet

Autodesk is restyling Revit's own dialogs: in Revit 2027 a first group (Rename, Worksharing, Synchronize with Central, New Drafting View and others) has the new style with light and dark themes. A tool that opens a grey window with a white list in the dark theme now looks broken beside them. So:

> A tool looks like a well-made part of Revit. Nobody should notice its style; everybody should find the button.

## Use the theme, do not style by hand

The starters have it already. For a window of your own:

| | pyRevit | C# |
|---|---|---|
| Files | `lib/dbtheme.py` and `lib/dbtheme.xaml` | `Theme.cs` and `Theme.xaml` (the same XAML file) |
| Turn it on | `dbtheme.apply(self)` after `forms.WPFWindow.__init__` | `Theme.Apply(this)` after `Content = ...` |
| Follow a theme change while open | call `dbtheme.apply` again in the external event or a Revit event handler | `Theme.RefreshAll()` in the `ThemeChanged` handler, as in `App.cs` |

It gives light and dark from one file, a dark title bar in C#, one main button, clear focus for the keyboard, and it steps aside when the user runs Windows in high contrast. Copying by hand: `assets/pyrevit/dbtheme.xaml` goes into the C# project as `Theme.xaml`.

In the XAML write names, never colours:

| Name | For |
|---|---|
| `Db.Title` (style) | The one line that says what the window will do |
| `Db.Support` (style) | Text that supports: reasons, hints, column headings |
| `Db.Primary` (style) | The one main button |
| `Db.Text`, `Db.Muted`, `Db.Window`, `Db.Surface`, `Db.Border` | Text, quieter text, window, fields and lists, thin lines |
| `Db.Error`, `Db.Warning`, `Db.Success` | A state, always together with the word |

An office with its own colours changes `Db.Accent` and its hover, pressed and text partners in both palettes, and keeps the contrast: 4.5:1 for text, 3:1 for the edges of fields. Leave the greys alone.

DataGrid, ListView and TabControl are not styled. Prefer the ListBox with columns from `window.xaml`; if one of them is needed, style it from the same names and look at it in the dark theme.

pyRevit 7.2.0 and newer has its own light and dark colours for `forms` windows. `dbtheme` sits on top, so the tool looks the same in older releases. Do not mix the two sets of names in one window.

.NET's own Fluent theme (`ThemeMode`) is not a shortcut: it starts with .NET 9, so among Revit years only 2027 could use it, and Microsoft marks it experimental.

## Layout rules

- **Order:** what will change, the input, the effect on each element, the action. The eye goes down once.
- **One title, one main button.** The title is a sentence with the count: "Set 'Fire Rating' on 42 doors from the selection."
- **The button says the result:** "Set on 39 doors", not "OK" or "Run". It counts while the user types and is off at zero. Cancel stays "Cancel". Keep Revit's place and order: bottom right, action first.
- **Spacing in steps of 4:** 4 between a label and its field, 8 inside a group, 16 between groups and around the window. Space separates groups; boxes and lines around everything do not.
- **Compact, not cramped:** 12 px text, 28 px fields and buttons. Revit users work with dense screens; phone-sized controls look wrong here.
- **Labels above fields,** sentence case, no colon. They survive translation and 150% scaling.
- **Show now and after side by side** for anything that changes a value.
- **Two levels of text** (normal and muted) and one weight for emphasis. More than that is noise.

## Every state has a design

An assistant usually draws only the full, happy screen. Draw these too:

| State | Show |
|---|---|
| Empty | Why it is empty and what to do: "Nothing to change. Type a different value." |
| Working | A count that moves and Cancel (card 6, ready as `dbprogress` and `Progress.Run`). Under two seconds: nothing |
| Partly possible | What will be skipped and why, before the click |
| Wrong input | One sentence under the field, with an example that would work; the button is off |
| Done | Changed and skipped, a way to select the skipped, and how to undo (ready as `dbresult` and `Results.Show`) |
| No model open | The reason, and the button is off (docked panels) |

## Current ideas: take these

- **Preview before anything is written,** with counts that follow the input.
- **Fewer choices at first,** the rest behind "More options". Remember the last values.
- **Light and dark as equals,** tested both.
- **Keyboard and screen reader from the start:** focus you can see, labels tied to fields, status text that is announced.
- **Search in long lists:** more than about 15 rows gets a filter box above the list.
- **When AI is part of the tool:** say what it read, show its proposal as a list the user can untick, never write without that step, and mark generated text as a draft. A form beats a chat box when the inputs are known.

## Leave these

- Glass, blur, gradients, shadows on everything, animated entrances. They date quickly, and a remote desktop draws them slowly.
- Big rounded cards, large icons and hero headlines from websites.
- Your own title bar. Windows' snap, scaling and accessibility come with the real one.
- Emoji as icons, and colour as decoration. Colour means: the main action, or a state.
- Your company logo in a daily dialog. The ribbon tab name is enough.
- Copying another product's artwork or icons.

## Before and after

```
Before                                   After
+- Tool ------------------------+        +- Set Fire Rating ------------------+
| Enter value:                  |        | Set 'Fire Rating' on 42 doors      |
| [            ]                |        | from the selection.                |
|                               |        |                                    |
| [Run] [Close] [Help] [Reset]  |        | New value                          |
+-------------------------------+        | [ 60 min                         ] |
                                         |                                    |
                                         | Will change: 39.  Will skip: 3.    |
                                         | 2 - Owned by another user          |
                                         |                                    |
                                         | Element         Now       After    |
                                         | Single [348211] (empty)   60 min   |
                                         | Double [348212] 30 min    60 min   |
                                         |                                    |
                                         | One Ctrl+Z undoes it.              |
                                         |        [Set on 39 doors] [Cancel]  |
                                         +------------------------------------+
```

## Sources

- Revit 2027 dialogs with light and dark themes: Autodesk Revit help 2027, What's New, "User Interface Updates".
- Specific labels on buttons, Cancel or Close by what it leaves behind: Microsoft, "UX checklist for desktop applications" (learn.microsoft.com/windows/win32/uxguide/top-violations).
- `ThemeMode`: Microsoft Learn, `Window.ThemeMode` (Windows Desktop 9 and 10, experimental, WPF0001).
- Contrast 4.5:1 for text and 3:1 for the edges of controls: WCAG 2.2, 1.4.3 and 1.4.11, used here as a target, not as a compliance claim.
- pyRevit's own palettes: `pyrevit/forms/_theme.py` at 7.2.0.

## Verify (5 minutes)

1. Open the window in Revit's light theme, switch to dark (File > Options > Colors) and open it again: every word, field edge and button is readable in both.
2. Tab through it: the focus is always visible and goes from top to bottom.
3. Turn on Windows' high contrast (left Alt + left Shift + Print Screen): the window uses the system colours.
4. Make the window as small as it goes, at 150% scaling: nothing is cut off.
5. Show it to a colleague for five seconds, hide it, and ask what the button does.
