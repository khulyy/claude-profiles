# Beginner's guide: use claude-profiles with an AI assistant

You do **not** need to be technical. `claude-profiles` is a command-line tool, which means you normally have to type commands. The easy way: let an AI assistant type them for you, one step at a time, while you stay in control.

What it does: it lets you use **more than one Claude account on the same Mac at the same time** (for example work and personal), without signing out and in again. There is no app window for the tool itself.

> The pictures in the README are drawn illustrations of the idea, not screenshots of the tool.

## What you need

- A Mac with **Claude Desktop** installed in your Applications folder.
- An AI assistant. Any works:
  - **One that can run commands on your Mac** (a coding assistant with a terminal, for example Claude Code, Cursor or Codex CLI). It does the typing; you only answer yes or no. This is the easiest.
  - **A chat-only assistant** (any chatbot). It tells you what to type; you copy each command into Terminal and paste the result back.

## Open Terminal (chat-only assistants)

Press `Cmd + Space`, type `Terminal`, press Enter. A window with a text prompt opens. Paste a command there and press Enter.

## Step 1: give your assistant the instructions

The project has a file written for AI assistants: [`AGENTS.md`](../AGENTS.md). It tells the assistant what the tool does, what it must never do (delete things, ask for your password, skip safety checks) and how to guide you.

- **Assistant with access to your files or the web:** just send the starter prompt below.
- **Chat-only assistant that cannot open links:** open <https://raw.githubusercontent.com/khulyy/claude-profiles/main/AGENTS.md>, select all, copy it, and paste it into the chat first. Then send the starter prompt.

## Step 2: copy and send this starter prompt

```text
I am not technical. I want to use "claude-profiles"
(https://github.com/khulyy/claude-profiles) so I can use more than one
Claude account on my Mac at the same time.

First read AGENTS.md from that project and follow it exactly.

Then:
- Ask me what I want to do, one question at a time.
- Explain every step in simple words, with no jargon.
- Before any command that changes or deletes something, tell me what it
  will do and wait for me to say yes.
- Never ask me for passwords or codes. I will type them myself in the
  Claude window.
- After each step, check that it worked and tell me what you saw.
- If anything fails, stop, show me the real error, and explain it.
```

## Step 3: tell it what you want (examples)

Send one of these after the starter prompt:

| I want to... | Say this |
|---|---|
| Add a second account | "Set up a second Claude account called work with a blue icon." |
| Make the terminal pick the right account | "Make every project inside my Work folder use the work account in the terminal." |
| Fix things after a Claude update | "Claude updated. Check my profiles and update the ones that are outdated." |
| Move a project folder without losing its chats | "I want to move my project folder from A to B and keep all its Claude conversations. Do a dry run first and show me." |
| Understand a problem | "Something is not working. Run the health check and explain the results in simple words." |
| Undo a move | "Undo the last project move. Here is the backup path it printed: ..." |
| Remove an account | "Remove the profile called work, but keep my data." |

## What to expect

- A **new Claude window** opens for each extra account. Sign in there, once. It remembers you.
- Each extra account gets **its own icon** in the Dock (coloured so you can tell them apart).
- Your original Claude is **never changed**.
- The assistant should ask before anything that changes things. If it doesn't, tell it to stop and ask.

## Staying safe

- **Say "show me first"** for anything you are unsure about. Many commands have a look-only mode.
- Moving a project makes a **backup** and can be undone. Keep the backup path it prints.
- Removing an account **keeps your data** unless you explicitly ask to delete it, and even then it goes to the Trash first. For an account built from folders you already had, the tool also makes you **type the account's name** before it deletes anything.
- Never paste passwords, one-time codes or API keys into a chat. The assistant never needs them.
- Quit a Claude window (`Cmd + Q`) when the assistant asks. It should not force-close anything for you. Before moving a project, also close any Terminal window where Claude Code is running inside that folder.

## Something went wrong?

Ask the assistant to run `claude-profiles doctor` and explain the result. If it cannot fix the problem, open an [issue](https://github.com/khulyy/claude-profiles/issues) and paste the output of that command (it contains no passwords), plus your macOS and Claude Desktop versions. Remove anything private first.

## What this tool cannot do

- It has no graphical interface.
- It does not share chats between accounts, and it does not raise or bypass usage limits. Use only accounts that are yours.
- It is unofficial and a Claude update can break it; the health check tells you quickly.
