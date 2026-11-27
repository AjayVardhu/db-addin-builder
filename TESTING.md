# Evidence log

The skill targets Revit 2021 to 2027. Each card earns evidence per year at three levels. Never round a level up.

| Level | How it is earned | Who |
|---|---|---|
| From docs | Written from Autodesk / pyRevit documentation | Starting point for every cell |
| Compiles | The GitHub "compile" check is green for that year (C# only) | Automatic, on every push |
| Ran in Revit | The card's Verify step was run in that year on a disposable model | Author (2024) and named contributors (other years) |

## 1. Compiles (C#) - filled by CI

Result of the GitHub run on 27 Nov 2026 (commit b113f83): every year built with 0 warnings and 0 errors. This covers the C# in `compile-check/Cards.cs` (cards 1 to 7). It does not cover the pyRevit or Dynamo code, or the project file template in the versions card.

| | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 | 2027 |
|---|---|---|---|---|---|---|---|
| compile-check/Cards.cs | PASS | PASS | PASS | PASS | PASS | PASS | PASS |

A red year is useful: it shows exactly which member is missing there. Fix the card, not the check.

## 2. Ran in Revit

Write PASS or FAIL with date, Revit build and who ran it. Blank means not run.

| Card | Language | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 | 2027 |
|---|---|---|---|---|---|---|---|---|
| 1 Threading | C# | | | | | | | |
| 1 Threading | pyRevit | | | | | | | |
| 2 Transactions | C# | | | | | | | |
| 2 Transactions | pyRevit | | | | | | | |
| 3 Units | C# | | | | | | | |
| 3 Units | pyRevit | | | | | | | |
| 4 Failures | C# | | | | | | | |
| 4 Failures | pyRevit | | | | | | | |
| 5 Worksharing | C# | | | | | | | |
| 5 Worksharing | pyRevit | | | | | | | |
| 6 Progress | C# | | | | | | | |
| 6 Progress | pyRevit | | | | | | | |
| 7 Versions: build and load | C# | | | | | | | |
| 8 Engine and forms | pyRevit | | | | | | | |
| UX: dark-theme icon | C# | n/a | n/a | n/a | | | | |
| UX: dark-theme icon | pyRevit | n/a | n/a | n/a | | | | |

For pyRevit rows also note the pyRevit version and engine.

## Author's plan with Revit 2024 only

1. Fill the whole 2024 column. Suggested order: cards 2, 3, 8, 1, 4, 6, 7, then 5 (needs two sessions on a workshared model).
2. Push to GitHub and read the compile results for all seven years.
3. Ask for the other columns from people who have those years: see [CONTRIBUTING.md](CONTRIBUTING.md).

2024 is a good year to own: it is the last .NET Framework release and the first with 64-bit ids and the dark theme, so it exercises both sides of most branch points. What it cannot show is behavior on .NET 8 and .NET 10 (2025 and later).

## After each run

1. Update the `Status` line at the top of the card, for example `Ran in Revit 2024 (C#, pyRevit). Compiles 2021-2027. Other years from docs.`
2. If the pattern needed a change to work, change the card and Cards.cs together and note it here.
