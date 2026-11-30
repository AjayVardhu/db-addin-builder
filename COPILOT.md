# Using db.Addin Builder with chat only

For offices where people have a chat assistant such as Microsoft 365 Copilot Chat and nothing else: no skill support, no pyRevit, no GitHub, no rights to install software.

It works, with limits. The assistant gets a shorter version of the rules, and the tools it writes run in Dynamo, which ships with Revit.

## What each person needs

- A chat assistant.
- Revit with Dynamo enabled (Manage tab > Dynamo).
- One of the two files below, shared internally. Nobody needs GitHub: one person downloads the package once and puts these files on a shared drive or in a Teams channel.

| File | What it is |
|---|---|
| `PROMPT.md` | The short rules. The part below its line fits in 8,000 characters, the limit for a Copilot agent's instructions. |
| `dist/db-addin-builder-all-in-one.md` | Every rule card in one file, for attaching to a chat. |

## Option 1 - a shared agent (best for an office)

One person sets it up; everyone else just opens it.

1. In Microsoft 365 Copilot, choose Create agent, then the Configure tab.
2. Name: `db.Addin Builder`. Description: "Helps you build and review Revit tools."
3. Instructions: paste everything below the line in `PROMPT.md`.
4. Leave Knowledge empty. Uploaded knowledge files need a paid Copilot licence for every user; the instructions alone are enough.
5. Share the agent with the team.

Whether people can create or share agents is decided by the organisation's admin. If the option is missing, use option 2.

## Option 2 - paste at the start of a chat

Start a new chat, paste the text below the line in `PROMPT.md`, then ask for the tool. Use a new chat for each tool, because long chats drift away from the rules.

## Option 3 - attach the full file

If the chat accepts file uploads, attach `dist/db-addin-builder-all-in-one.md` and write: "Follow the attached db.Addin Builder rules for everything in this chat." This gives the assistant the full cards rather than the short rules.

## What to type

Say three things up front:

- "I can't install anything. I only have Revit and Dynamo."
- your Revit year
- the job in Revit terms: "List all doors with no Mark" or "Set Comments to CHECKED on the selected walls."

The assistant should answer with one complete Python script for a Dynamo Python Script node and the steps to run it.

## Limits to know

- A chat assistant cannot open your model, run the script or see the result. You run it and paste back any error text.
- The short rules cover less than the full skill. Treat every tool as untested until you have checked it on a disposable synthetic model.
- No progress bar or Cancel exists in Dynamo. Try a small selection first.
- Revit macros are a second no-install route, but only in Revit 2024 and older.
- Check your company's rules for running scripts on project models before using a tool on live work.
