# Revit test session - Phase 2 and Phase 3

For Revit 2024 with pyRevit. Written so the session needs no planning: do one test, write down or screenshot the result, go to the next. Every test says what should happen. Anything different is a finding, not a failure on your side: note it and continue.

**Use a disposable test model, never a live or client project.** A small model you made yourself with at least 10 doors and a few walls is enough. Save it before you start.

**Limits of this session:** T3 checks a CSV round trip inside one model only; it does not check what happens if the file is imported into a different model or after someone else edited the values. T4 needs the test download built from this version of the repository; an older download has the old Modeless buttons.

Time: about 60 minutes in total. The tests are independent; stop after any of them.

## Setup (10 minutes)

### S1. pyRevit test extension

1. Choose the exact commit you want to test. In GitHub Actions, open a successful **Checks** run for that commit, not just the newest green run. Record its commit SHA.
2. Download **MyTools-pyRevit-tests** from that run. Use the `TEST-SESSION.md` included in that ZIP, so the procedure and buttons come from the same revision. If you cannot verify the revision, skip T4. If the ZIP is unavailable, generate the extension from a checkout of the desired commit with `python tools/make_test_extension.py --out revit-test-build` and use the guide copied there.
3. Close Revit.
4. If `D:\pyRevit-Extensions\MyTools.extension` already exists, move it to a dated backup **outside every pyRevit extension directory**. Do not delete it. After testing, close Revit, move the test copy out and restore the original.
5. Unzip the download so that `D:\pyRevit-Extensions\MyTools.extension` exists again.
6. Start Revit 2024 and open the copy of the model.

Expected: a **MyTools** tab with a **Tests** panel and 11 buttons: Doors Without Mark, Set Comments, Set With Window, Move Up, Pick Esc Test, Compare With Rehearsal, Doors To CSV, Doors From CSV, Modeless A, Modeless B, Open Panel. No error window appears while pyRevit loads (the extension's startup.py registers the docked panel for T4p).

If the tab is missing: pyRevit tab, Settings, Custom Extension Directories must list `D:\pyRevit-Extensions` (the parent folder), then Reload.

### S2. C# test add-in

1. Download **DbTestAddin-Revit2024** from the same verified Checks run. If no matching C# artifact is available, skip the C# section.
2. Right-click the downloaded zip, **Properties**, tick **Unblock** if it is shown, OK.
3. Unzip it anywhere, for example the Desktop.
4. Close Revit.
5. Open the folder **Revit 2024** inside it and double-click **Install.cmd**. If Windows asks whether to run it, choose Run (More info, Run anyway).

Expected: a black window that says `Installed DbTestAddin for Revit 2024.` Press a key to close it.

6. Start Revit 2024.

Expected: Revit asks about an unsigned add-in named DbTestAddin. Choose **Load Once** (do not change your office's add-in security settings). A **Db Test Addin** tab appears with 4 buttons: Doors Without Mark, Set Comments, Pick Wall, Comment Editor.

Record for S2: the exact text of the unsigned add-in question (screenshot), and whether the buttons have icons.

To remove the add-in later: delete the folder `DbTestAddin` and the file `DbTestAddin.addin` in `%AppData%\Autodesk\Revit\Addins\2024`.

---

## Part 1 - pyRevit (MyTools tab)

### T0. Compare with the rehearsal (2 minutes, the most useful one)

`db_rehearse.py` plays tools on a stand-in for Revit. This button asks the real Revit the same 28 questions.

1. Open a copy of a project that has doors, rooms, sheets with views, and is not workshared. Click **Compare With Rehearsal**, answer Yes.
   Expected: a report with `same: ... DIFFERENT: ... not tested: ...` and one line for each question. The model is not changed and there is nothing new in the Undo list.
2. Copy the whole report and send it. Every line that says DIFFERENT is a mistake in the stand-in, and worth more than all the others.

### T1. Starters again (3 minutes)

The two starters changed since they last passed (they now find parameters in any Revit language).

1. Click **Doors Without Mark** with nothing selected.
   Expected: a small list "Nothing is selected. Work on:" with three choices: "Pick elements now", "Active view (N doors)", "Whole model (N doors)". Choose **Whole model**.
   Expected: a report with a count of doors checked and doors with an empty Mark. The model is not changed. The report ends with the counts: in Revit 2024 with pyRevit 6.5 and IronPython 2.7 no line starting "Running in" follows them. If such a line appears, copy it into the result.
1a. Click **Doors Without Mark** again with nothing selected and press **Esc** on the list.
   Expected: nothing happens, no error in the output window.
1b. Click it once more, choose **Pick elements now**, select 2 doors and a wall, click **Finish**.
   Expected: the report says 2 checked (picked elements). Then repeat and press **Esc** instead of picking: nothing happens, no error.
2. Select 3 doors. Click **Set Comments**. Confirm.
   Expected: a report "Changed: 3". Comments of the 3 doors is `CHECKED`.
3. Press Ctrl+Z once.
   Expected: all 3 are reverted by that one Ctrl+Z.
4. Select one door or wall. Click **Move Up**, type `500` (in a metric project), OK.
   Expected: it moves up 500 mm and the report states the distance in the project's units. One Ctrl+Z puts it back. (This passed on 28 Nov; the helper behind it was touched since.)

### T1w. Set With Window - the dialog starter (5 minutes)

New on 30 Nov 2026 (the `--kind window` starter). Not run in Revit by anyone yet.

1. Select 3 doors. Click **Set With Window**.
   Expected: a dialog titled "Set With Window". Top line: "Set 'Comments' on 3 elements from the selection." A box under "New value" holding `CHECKED`, with the text selected. Below: "Will change: 3. Will skip: 0." and a list of 3 rows with the columns Element, Now ("(empty)") and After (`CHECKED`). At the bottom right a blue button "Set on 3 elements", then Cancel.
   Record: a screenshot, in the Revit theme you use (light or dark). Is every text readable? Then switch Revit's theme (File > Options > Colors), open the dialog again and take a second screenshot.
2. Type `A` over the value.
   Expected: the After column changes at once to `A`.
3. Press **Esc**.
   Expected: the dialog closes. Nothing changed, no new Undo entry, no error.
4. Click **Set With Window** again, type `WINDOW`, press **Enter**.
   Expected: a report "Changed: 3 | Skipped: 0 | Scope: selection". One new Undo entry "Set Comments on elements".
5. With the same doors selected, click **Set With Window** again.
   Expected: the box now holds `WINDOW` (it remembered). "Will change: 0. Will skip: 3." with "3 - Already 'WINDOW'", the list says "Nothing to change. Type a different value.", and the main button is **off**. Press Cancel.
6. Press Ctrl+Z once. Expected: the 3 doors are back to their old Comments.
7. Drag a corner of the dialog to make it larger. Expected: the list grows with it. If Windows display scaling is 125% or 150%, record whether any text is cut off.

### T2. Esc during a pick - card 9 (5 minutes)

Click **Pick Esc Test**. A list of three tests appears. Run it three times, once for each.

1. Choose **A - raw pick, not handled**. When Revit waits for a pick, press **Esc**.
   Expected: the output window shows "A - what Revit raised on Esc" with a Type, "Is OperationCanceledException: True", and a Message.
   **Record: screenshot of this window.** The message text goes into the error decoder.
2. Choose **B - raw pick, handled**. Press **Esc**.
   Expected: only a small message "B: Esc was handled...". No error window, no red text.
3. Choose **C - pyRevit pick_element**. Press **Esc**.
   Expected: a small message "C: revit.pick_element returned None on Esc. PASS."
4. Open the Undo list (the arrow beside Undo).
   Expected: nothing new was added by these three runs.

### T3. Excel round trip - data exchange (15 minutes)

Preparation: pick one door and set its **Mark** to `001` and its **Comments** to `Tür, links` (copy this text; it has an accented letter and a comma).

1. Click **Doors To CSV** with nothing selected. Save as `Doors.csv` on the Desktop.
   Expected: a report "Exported: N door(s) from the whole model | Model unchanged".
2. Open `Doors.csv` in Excel.
   Expected: one row per door. Columns: UniqueId, ElementId (read only), Level (read only), Mark, Comments, Sill Height with a unit in square brackets, then the same three again marked "(exported, do not edit)", then Model (read only). `Tür, links` shows correctly, in one cell.
   **Record: what the Mark cell `001` shows in Excel** (probably `1`; this is Excel's doing and the test wants to see it).
3. In Excel: sort the rows by the Level column. Change **Comments** on two other doors to `TEST A` and `TEST B`. Change nothing else.
4. File, Save As, type **CSV UTF-8 (Comma delimited)**, same name. Close Excel.
5. Click **Doors From CSV** and pick the file.
   Expected: a question listing the edited cells, as `Comments: '' -> 'TEST A'`, with the buttons **Write 2 change(s)** and **Cancel**. It lists only the 2 comments you changed. If Excel changed `001` to `1`, it changed the "exported" column the same way, so that Mark is not listed.
   **Record: screenshot of this question.**
6. Choose **Write 2 change(s)**.
   Expected: a report "Changed: N cell(s)" with a table of Was and Now. The two doors you edited have the new Comments, although the rows were sorted.
7. Press Ctrl+Z once.
   Expected: every change from the import is reverted by that one Ctrl+Z.
8. Click **Doors From CSV** again with the same file and choose **Write 2 change(s)**.
   Then click it a third time with the same file.
   Expected the third time: "Nothing was changed. No edited cell needs writing." and nothing new in the Undo list.
9. Open `Doors.csv` in Excel and leave it open. Click **Doors To CSV** and save over the same file.
   Expected: a plain message that the file could not be written and to close it in Excel. **Record: screenshot**, whatever appears (a plain message or a red error both tell us something).
10. In Excel: File, Save As, type **CSV (Comma delimited)** (not UTF-8), name `Doors-ansi.csv`. Close Excel. Click **Doors From CSV** and pick `Doors-ansi.csv`.
    Expected: a message that the file is not saved as UTF-8 and how to save it. Nothing is changed.

### T4. Window that stays open - card 1 (10 minutes)

**Use a saved, disposable, non-workshared copy.** A intentionally disables persistence and may crash Revit. Do not open production models during this comparison.

1. Run **Modeless B first**. Record Revit build, pyRevit version, loader if known, and the output line showing expected and resolved persistence. Both must be `True` for B. If flags are missing or disagree, stop and mark that run unscored.
2. Select two doors in the original synthetic model, type a fresh value, and click Apply. It targets the selection when Revit starts Apply. Verify the built-in Comments field changed; if there is a same-named custom field, it must not change. Try a second Apply after the first completes, on two different doors. Both applies should work. Repeating with the same value should create no edit.
3. Switch to a second disposable model while the window remains open. Apply must not edit either model or add an Undo entry. Return to the original, close the window, and verify one Ctrl+Z per successful Apply restores the values.
4. Reopen the same saved baseline and run **Modeless A regardless of B's result**. The two flags must both be `False`. Repeat the same selection and edit sequence. Record how far A gets: successful Apply, error, no response or crash. Restart Revit and reopen the disposable copy if needed. A is deliberately non-persistent; a crash is an observation, not required to pass.
5. Record both variants, their resolved flags and whether the second Apply and Undo worked. Never count a flag mismatch or an unverified build as evidence about persistence.

### T4p. Docked panel - card 15 (8 minutes)

1. With the copy of the model open, click **Open Panel**. Expected: a panel named **Set Comments** opens, tabbed behind the Project Browser (pyRevit 6 and later), and its first line says `Model: <your model's name>`.
2. Select two doors, type a value, click **Apply to selection**. Expected: the result names the model, "changed 2"; the doors' Comments show the value; one Ctrl+Z undoes both.
3. Open a second disposable model (or a new project) and switch to it. Expected: the panel's first line names the second model. Apply writes only there.
4. Close both models. Expected: the panel says "Open a project to use this panel." and Apply is greyed out.
5. Open the copy again, pyRevit tab, **Reload**. Expected: no "already registered" error; Open Panel still works.
6. Drag the panel to dock on the right, close Revit, start it again, open the model, click Open Panel. Expected: it opens on the right.

Record: the Revit build, pyRevit version, and anything that differs, with a screenshot of the panel.

---

## Part 2 - C# add-in (Db Test Addin tab)

### T5. The add-in loads (2 minutes)

Already seen in setup S2. Record: tab present yes or no; icons present yes or no; hover over a button and note the tooltip (it ends with a version number).

### T6. Doors Without Mark, read only (2 minutes)

1. Nothing selected. Click **Doors Without Mark**.
   Expected: a dialog "Nothing is selected." with three choices: "Pick elements now", "Active view (N doors)", "Whole model (N doors)", and Cancel.
2. Choose **Whole model**.
   Expected: a dialog "Checked: N (whole model) Empty Mark: M". If M is more than 0 it asks whether to select them.
3. Choose Yes.
   Expected: those doors are selected. The Undo list has nothing new.

### T7. Set Comments, write (5 minutes)

1. Select 3 doors. Click **Set Comments**.
   Expected: a question "Set Comments to 'CHECKED' on 3 element(s) from the selection?" with the buttons **Set Comments on 3 element(s)** and **Cancel**.
2. Choose **Set Comments on 3 element(s)**.
   Expected: "Changed: 3 Skipped: 0 Scope: selection" and "One Ctrl+Z undoes this whole change."
3. Open the Undo list.
   Expected: exactly one new entry, "Set Comments on elements".
4. Press Ctrl+Z once. Expected: all 3 reverted.
5. Select the same 3 doors and click **Set Comments**, **Set Comments on 3 element(s)**. Then, with them still selected, click **Set Comments** again.
   Expected the second time: "Nothing to change. 3 element(s) checked." with "Skipped: 3" and a link "Select the skipped elements". Show details lists each as "Already 'CHECKED'". No new Undo entry.
6. Clear the selection (Esc). Click **Set Comments**.
   Expected: "Nothing is selected." with two choices: "Pick elements now" and "Active view (N elements)", and Cancel. Choose **Cancel**.
   Expected: nothing happens, no error dialog.
7. Click **Set Comments** again and choose **Pick elements now**. Press **Esc** in Revit.
   Expected: nothing happens, no error dialog, no new Undo entry.

### T8. Pick Wall, Esc (3 minutes)

1. Click **Pick Wall**. Look at the bottom-left status bar.
   Expected: it reads "Pick a wall (Esc to cancel)". Moving over doors or floors does not highlight them; walls do.
2. Press **Esc**.
   Expected: nothing. No error dialog of any kind.
   **Record: if any dialog appears, screenshot it.**
3. Click **Pick Wall** again and click a wall.
   Expected: a dialog with the wall type name and "Length:" in the project's units, as Properties shows it.

### T9. Comment Editor, window that stays open (8 minutes)

**Save the model first.**

1. Click **Comment Editor**. A small window opens.
   Expected: the cursor is already in the text box.
2. Type `CSHARP` in the box.
   **Record: does typing work normally?** (Letters going to Revit as shortcuts instead of into the box is a known risk.)
3. Select 2 doors in Revit, click **Apply**.
   Expected: the window shows "Changed: 2 Skipped: 0 in <model name>". Comments is `CSHARP`.
4. Select 2 other doors, click Apply. Expected: the same for them.
5. Click the **Comment Editor** ribbon button again while the window is open.
   Expected: no second window; the first comes to the front.
6. Clear the selection, click Apply.
   Expected: "Nothing is selected. Nothing was changed."
7. Close the project (not Revit) while the window is still open. Click Apply.
   Expected: "No project is open. Nothing was changed." Revit does not crash.
8. Close the window. Reopen the copy.

### T10. Icons follow the theme (2 minutes, optional)

File, Options, Colors, UI active theme: switch between Light and Dark.
Expected: the 4 button icons change between dark rings and light rings without restarting Revit.

---

## Part 3 - tools made with the skill (pyRevit, 0.10.0)

Not run in Revit by anyone yet. Use a copy of a model. Each test stands alone, about 5 minutes; one is enough to help.

### S3. Make the test tab

With the skill installed, ask your assistant: *"Make a pyRevit extension named DbTry with one button for each kind: rename, number, set, sheets, place and report. Pack it."* It gives you `DbTry.zip` and the install steps. By hand, from a copy of this repository, run this once for each kind and button name, then the last line:

```
python skills/db-addin-builder/scripts/db_new_pyrevit.py --out try --extension DbTry --button "Rename Views" --kind rename
python skills/db-addin-builder/scripts/db_finish.py try
```

Expected: after Reload a **DbTry** tab with your buttons, and no error window.

### T11. Rename views

1. Select nothing, click **Rename Views**, tick two views, type `TEST_` as the prefix.
   Expected: the list shows each name now and after, and changes while you type. The main button names the number of views.
2. Run it.
   Expected: 2 renamed. One Ctrl+Z brings both names back.
3. Rename one view to a name that another view of the same type has.
   Expected: it is skipped, with the reason.

### T12. Number doors

1. Empty the Mark of two doors. Click **Number Doors**, choose the whole model, run.
   Expected: 2 numbered, after the highest number in the model. One Ctrl+Z empties them again.
2. Put one door without a Mark into a group and run again.
   Expected: that door is skipped, with the reason.

### T13. Set Comments

1. Select two elements, run with a new text.
   Expected: 2 changed. One Ctrl+Z brings the old values back.
2. Leave the box empty.
   Expected: nothing can be changed until you type a text or tick the box that empties the parameter.

### T14. Sheets from Excel

1. Make a list with the headings Sheet Number and Sheet Name and three rows: a new number, a number that exists, and a row without a name. Close Excel or leave it open.
   Expected: 1 sheet created, 2 skipped with reasons. One Ctrl+Z removes the sheet.

### T15. Place views

1. Open an empty test sheet with a title block, add a text note. Click **Place Views**, tick a plan, a legend and a schedule, drag a box over the free part of the sheet.
   Expected: nothing overlaps, nothing covers the note, nothing leaves the box. One Ctrl+Z removes all three.

### T16. Model report

1. Click **Model Report**.
   Expected: the number of warnings equals Manage > Review Warnings. A link in each table selects its element. Ctrl+Z has nothing new to undo.

---

## What to send back

For each test: PASS, or what was different, with a screenshot. The three screenshots that matter most even if everything passes:

1. T2 step 1: the text Revit gives on Esc.
2. T3 step 5: the import question.
3. S2: the unsigned add-in question.

Also tell: Revit build number (Help, About) and pyRevit version, if either changed since 28 Nov 2026.
