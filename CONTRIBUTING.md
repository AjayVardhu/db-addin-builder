# Help verify a card in your Revit version

The author tests in Revit 2024. Every other year needs someone who has it installed. A single verified card is a real contribution and you will be credited by name in [TESTING.md](TESTING.md).

**Most wanted:** Revit 2025, 2026 and 2027 (the .NET 8 and .NET 10 years), any card. Then 2021 to 2023. Cards 1, 2 and 5 matter most, because a fault there changes the model.

## Verify a card (about 5 minutes)

1. Pick a card in `skills/db-addin-builder/references/` and a Revit year that is blank in TESTING.md.
2. Use a disposable sample model. Never a live project.
3. Put the card's "Right pattern" into a small command (C#) or a pyRevit button.
4. Follow the card's **Verify** steps exactly.
5. Send the result with the [card test form](https://github.com/AjayVardhu/db-addin-builder/issues/new?template=card_test.yml) (or an issue titled `Verify: card <number> - Revit <year> - <C# or pyRevit>`) with:
   - PASS or FAIL
   - Revit build number (Help > About), and pyRevit version and engine if used
   - For FAIL: what happened, and the change that fixed it if you found one

## Report a fault the cards do not cover

Open an issue with the symptom a user sees, the code that causes it, and the Revit year. Symptoms users actually hit are the most valuable input.

## Rules

- No employer or client code, standards, templates or model data.
- Do not paste text from other repositories or from Autodesk documentation; describe and link.
- A result is for the year and build you ran. Do not report other years by assumption.

## Changing the skill itself

Read [ARCHITECTURE.md](ARCHITECTURE.md) first: it shows which file is the source for each rule and which files are generated from it, and the checks a change must pass.
