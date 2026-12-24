# UI/UX defaults for Revit tools

**Status:** Design principles are established; the Revit-specific mappings are the author's judgment. Theme and icon API notes: From docs.

Each row takes a recognised usability principle and turns it into something concrete to build. Apply them by default when writing any dialog, message or ribbon button. This file is the minimum to build with. For which familiar screen to copy, ready screens and wording, and improving a screen with users' feedback, follow references/ux-patterns.md; to judge or improve an existing interface, follow references/ux-review.md.

## Principles mapped to Revit

| Principle | What it means in a Revit tool |
|---|---|
| Jakob's law - people expect your tool to work like the ones they know | Copy Revit's own dialogs: the action and Cancel bottom right, the action named for its result ("Set on 39 doors"), Apply only when the window stays open. Use Revit's words exactly: Category, Family, Type, Instance, Workset, Phase, Sheet, View. Never "object", "item" or "entity". |
| Visibility of system status (Nielsen 1) | Show what is in scope before running: "42 doors selected" or "No selection - will use the active view (318 doors)". Show progress on long runs. End with a result. |
| User control and freedom (Nielsen 3) | Cancel always works and leaves the model unchanged. One Ctrl+Z reverses the whole action. Esc closes a dialog without applying. |
| Error prevention (Nielsen 5) | Parameters, categories, worksets and levels are picked from lists read from the model, never typed. Disable Apply until inputs are valid. Show a count of what will change before a large write. |
| Recognition rather than recall (Nielsen 6) | Remember the last-used settings per user. Show units beside every number. Show the current value next to the new one. |
| Help users recover from errors (Nielsen 9) | A message says what happened, to which elements, and what to do: "3 doors have no Mark. Select them?" Offer to select or isolate the elements. Never show a stack trace; write it to a log. |
| Hick's law - more choices, slower decisions | One primary action per dialog. Hide rarely used options behind "More options". Good defaults so most users just press Enter. |
| Fitts's law - small, far targets are slow | The main tool gets a large ribbon button; secondary tools go in a pulldown or stacked small buttons. Do not put destructive actions next to the primary button. |
| Proportional friction | Reading or selecting needs no confirmation. Ask to confirm only when the change is large or hard to reverse, and say how large: "Change Mark on 1,240 doors?" |
| Do not rely on colour alone (accessibility) | Mark errors with an icon and text as well as colour. Aim for readable contrast in both themes. Treat web contrast figures as guidance for a desktop tool, not as a compliance claim. |
| Keyboard conventions (Windows) | Enter triggers the default button, Esc cancels, Tab order follows reading order, the first input has focus on open. |

## Selection scope, in order

1. If elements are selected, use them (filtered to the categories the tool handles) and say how many were ignored.
2. If nothing is selected, offer: pick now, active view, or whole model, each with its count. Never fall back to the whole model silently. The starters do this (`dbui.choose_scope`, `Tools.Targets`).
3. Whole-model scope always shows a count first.

## The result report

Every writing command ends with the same shape: changed N, skipped N (with reasons), warnings N (grouped). Make ids clickable where the platform allows. For more than about 20 rows, offer export to CSV.

## Ribbon and icons

- Large button image 32 x 32 px, small 16 x 16 px. Provide both.
- Every button has a tooltip that says what it does and what it needs selected.
- Dark theme (Revit 2024 and later): a black icon vanishes on the dark ribbon. In C#, read `UIThemeManager.CurrentTheme` and swap images, and handle the theme-changed event. In pyRevit, ship `icon.dark.png` beside `icon.png`.
- Command names are verb plus object in Revit terms: "Renumber Doors", not "Door Tool" or "Process".

## Window basics

- Light and dark theme, spacing, type and button styles come from the starters' theme: references/ux-look.md. No colour is written in a window.
- Every state is drawn: empty, working, partly possible, wrong input, done.
- Owner is Revit's main window, so the dialog never hides behind Revit.
- Resizable when it contains a list; remember size and position.
- Check at 125% and 150% Windows display scaling; fixed pixel layouts clip text.
