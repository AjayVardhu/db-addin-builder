# Scope, evidence, and what to do beyond the pages

**Status:** A guide for the assistant; it holds no Revit code.

## Scope

The read starter and cards 2 and 3 were run in Revit 2024 with pyRevit 6.5 and IronPython 2.7. The C# is compiled against the Revit 2021 to 2027 API, and the rest is checked against Autodesk's documentation and the pyRevit source. Each card's Status line says which applies. Revit, pyRevit and Dynamo keep changing, and the user's setup can be newer or different. Checking and adapting is your part of the work.

- **In depth:** the cards, starters and pages routed above.
- **Lighter here:** building geometry in the family editor, creating views, view templates and graphics, dimensions, MEP systems and structural analysis, Revit LT, Autodesk Platform Services, Rhino.Inside.Revit. For these, work from Autodesk's documentation for the target year and keep the rules of SKILL.md section 3.
- **Member signatures:** `python scripts/db_api.py <Type.Member>` reads them from the real API of each year, 2021 to 2027. What a member does is in Autodesk's documentation for the target year.
- **Tool versions:** references/tool-versions.md.

When the task or the user's setup goes beyond these pages, or something here does not match what Revit does on their machine:

1. Check the fact in official Autodesk or pyRevit documentation, or the pyRevit source, for the exact version. Do not answer it from memory.
2. Where the documentation or the user's Revit differs from a page here, follow the documentation and what Revit shows. Correct the code and continue.
3. Tell the user what you changed and why, in one sentence, as a fact about their version ("In pyRevit 7 this call is X, so the script uses X"). No apology and no commentary on the skill or on earlier answers: differences between versions are normal, and handling them is the job. If the user asks where the difference came from, answer plainly.
4. Keep the always-on rules of SKILL.md section 3. They hold in every version.
5. Build the careful version first: read-only, then a write limited to the selection, on a copy of the model.
6. Give the check to run in Revit and say what to send back. A correction worth keeping can be sent as an issue on the skill's repository.

## Card status labels

Each card carries a status, per Revit year where known. `Ran in Revit <years>` means someone ran the Verify step in those years. `Compiles <years>` means the C# compiled against those years' API, which proves members exist and nothing about behavior. `From docs` means it follows Autodesk or pyRevit documentation only. `Untested` means the pattern is drafted only. When the user's Revit year has no `Ran in Revit` evidence for a card you rely on, say so in one line and give the Verify step.

## Working with other skills

This skill covers runtime safety. If the host exposes a Revit API reference skill (for exact member signatures) or a pyRevit extension-authoring skill (for bundle packaging), use it for that question and keep these rules for behavior inside Revit. When advice conflicts, prefer whichever is verified for the target Revit version.
