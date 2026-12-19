# AGENTS.md: how an AI assistant should use claude-profiles

This file is written for **an AI assistant** (any model, any tool: a coding agent with a terminal, or a chat assistant that only suggests commands) that is helping a person use `claude-profiles`. The person may have **no technical background**. Read all of it before you run or suggest anything.

If you are an AI helping someone **change this repository's code**, read [the last section](#if-you-are-changing-the-code) instead, and [CONTRIBUTING.md](CONTRIBUTING.md).

## What this tool is (in two lines)

`claude-profiles` lets one Mac run **several Claude accounts at the same time**. Each account is a "profile": its own copy of the Claude Desktop app (own login, own data, own Dock icon), plus a matching setup for the terminal tool Claude Code. It is a **command-line tool with no graphical interface**. It is unofficial and not affiliated with Anthropic. It cannot get around any usage limit.

## Rules you must follow

1. **Explain, then ask, then act.** Before any command that changes something, say in one or two plain sentences what it will do, and wait for a clear "yes". Read-only commands (`list`, `which`, `doctor`, `version`, `help`, `router status`, and `move` **without** `--apply`) need no confirmation.
2. **Dry run first.** For `move`, always run it without `--apply` first, show the person the summary, and only then ask to apply.
3. **Never add `--yes` or `--force` on your own.** These switches skip safety checks. Use them only if the person has read the warning and explicitly told you to.
4. **Never touch the default Claude.** Do not edit, delete or move `/Applications/Claude.app`, `~/Library/Application Support/Claude`, or `~/.claude`. The profile named `default` means exactly that, and the tool never modifies it.
5. **Never edit Claude's files by hand** (anything under `~/Library/Application Support/Claude*` or `~/.claude*`, `.claude.json`, `local_*.json`). Use the commands below; they back up and verify.
6. **Never ask for, type, store or print passwords, one-time codes, API keys or tokens.** Signing in happens inside the Claude window, typed by the person. Never print or log a `claude://` link: it carries a one-time sign-in code.
7. **Do not kill Claude processes.** If a command says a profile is running, ask the person to quit it themselves (Cmd+Q on that window) and try again.
8. **Never delete data.** `remove` keeps the person's data unless `--purge` is given, and `--purge` only moves it to the Trash. Do not use `rm` on profile folders.
9. **Verify, don't assume.** After every change, run the matching check from the table below and report what you actually saw. If a command fails, show the real error message and stop; do not retry with stronger flags.
10. **Do not invent options.** If unsure, run `claude-profiles help` or `claude-profiles <command> --help`. Do not promise features that are not listed here (see "What it cannot do").
11. **Speak the person's language**, keep it short, avoid jargon (say "window" or "account", not "bundle id" or "CLAUDE_CONFIG_DIR"), and do **one step at a time**.

## Requirements (check before starting)

- A Mac (macOS only), with **Claude Desktop installed in `/Applications`**.
- zsh (the default Terminal shell on current macOS).
- For `router` and coloured icons: the Xcode Command Line Tools (`xcode-select --install`). For `move`: `python3` (the same tools provide it).
- To use profiles in the terminal (`run`, `auto`): the Claude Code `claude` command on the PATH.

Quick check: `claude-profiles doctor` prints `ok`, `note` or `FAIL` lines and says what to run to fix each problem.

## Words you will see

| Word | Meaning |
|---|---|
| profile | One extra Claude account setup: its own app, login and data. Named with lowercase letters, digits and dashes (`work`, `client-a`). |
| `default` | The person's original Claude Desktop and `~/.claude`. Never modified. |
| data folder | Where a profile's Claude Desktop keeps its login and chats: `~/Library/Application Support/Claude-<name>`. |
| config folder | Where a profile's Claude Code keeps its settings and history: `~/.claude-profiles/profiles/<name>/config`. |
| map | A rule "everything under this folder uses that profile" for the terminal. The longest matching folder wins. |
| router | A small background app that sends the `claude://` sign-in link to the right window. |

## Commands

| Command | What it does | Changes things? | After it, check with |
|---|---|---|---|
| `claude-profiles help` | Lists commands. | No | none |
| `claude-profiles version` | Prints the version. | No | none |
| `claude-profiles doctor` | Checks versions, signatures, map, router, shell setup. | No | none |
| `claude-profiles list` | Profiles, versions, running or closed. | No | none |
| `claude-profiles add <name> [--title "Display Name"] [--color blue]` | Creates a profile and its app in `~/Applications`. Colors: red yellow green teal blue purple pink gray (or hue degrees). | Yes | `list`, then `doctor` |
| `claude-profiles add <name> --data-dir <folder> --config-dir <folder>` | Same, but **adopts existing folders** instead of creating new ones (absolute paths; nothing is copied or moved). | Yes | `list`, `doctor` |
| `claude-profiles open <name\|default>` | Opens that profile's Claude Desktop. The person signs in once, in that window. | No (opens an app) | the window shows the right account |
| `claude-profiles update [name…\|--all]` | Rebuilds profile apps from the installed Claude.app (keeps login and data). **The profile's window must be closed.** | Yes | `doctor` |
| `claude-profiles remove <name>` | Removes the profile's app. Data is kept. | Yes | `list` |
| `claude-profiles remove <name> --purge` | Also moves the profile's data to the Trash. If the profile adopted existing folders, it lists them and asks the person to type the profile name to confirm; run by an agent with no terminal it refuses and says to pass `--yes` (see "Remove a profile"). | **Yes, destructive-ish** (Trash) | `list` |
| `claude-profiles map <folder> <name\|default>` | Terminal: everything under `<folder>` uses that profile. | Yes | `claude-profiles which <folder>` |
| `claude-profiles unmap <folder>` | Removes a rule. | Yes | `which <folder>` |
| `claude-profiles which [folder]` | Which profile owns the folder (`default` if none). | No | none |
| `claude-profiles run <name\|default> [args]` | Runs the `claude` command as that profile. | No | none |
| `claude-profiles auto [args]` | Runs `claude` as the profile mapped to the current folder. (The shell function `claude` calls this.) | No | none |
| `claude-profiles move <old> <new>` | **Dry run**: shows what moving a project folder would change. | No | none |
| `claude-profiles move <old> <new> --apply` | Moves the folder and fixes every Claude conversation so it stays attached. Backs up, checks, rolls back on failure. Letter-case-only renames work; moves across disks are refused. | **Yes** | `which <new>`, open the profile and look for the chats |
| `claude-profiles move <old> <new> --apply --refs-only` | The folder was already moved by hand; only fix the references. | Yes | same |
| `claude-profiles move --undo <backup folder>` | Reverses a finished move (the backup folder is printed by `--apply`). | Yes | same |
| `claude-profiles router install\|uninstall\|status` | The sign-in link router. `install` builds a small app and a background launch agent. | Yes (except `status`) | `router status` |
| `claude-profiles isolate [folder]` | Experimental. Keeps account-wide connectors out of one project. | Yes | read the printed result |

After `./install.sh`, the shell also has: `claude` (picks the profile from the current folder and prints `[claude profile: <name>]`), `claude-<name>` (one per profile), and `claude-as <name>`. Setting `CLAUDE_PROFILES_NO_WRAP=1` before the shell setup loads keeps the person's own `claude` untouched.

## Playbooks

### First-time install
1. Ask: "Is Claude Desktop installed in your Applications folder?" If not, ask them to install it from Anthropic first.
2. `git clone https://github.com/khulyy/claude-profiles.git` then `cd claude-profiles && ./install.sh`. This adds one block to `~/.zshrc`. Tell the person to **open a new Terminal window** afterwards.
3. Verify: `claude-profiles doctor`. Explain any `FAIL` line in plain words, using the fix it prints.

### Set up a second account
1. Ask what to call it (a short lowercase word like `work`) and, optionally, a colour.
2. Confirm, then `claude-profiles add work --color blue`.
3. `claude-profiles open work`. Tell the person: "A new Claude window opens. Sign in with the other account there, once. It remembers."
4. Optional but recommended: `claude-profiles router install` (needs the Command Line Tools). It makes sure the sign-in link lands in the right window. Explain that it runs quietly in the background and can be removed with `router uninstall`.
5. Verify: `claude-profiles list`.

### Make the terminal pick the account by folder
1. Ask which folder belongs to which profile (for example `~/work` → `work`).
2. `claude-profiles map ~/work work`, then verify with `claude-profiles which ~/work/some-project` (should print `work`).
3. Tell the person: in a project under that folder, typing `claude` now prints `[claude profile: work]` and uses that account.

### After Claude Desktop updates
Profile apps are copies; they do not update by themselves.
1. `claude-profiles doctor`. If it says a profile is outdated:
2. Ask the person to **quit that profile's window** (Cmd+Q). Then `claude-profiles update <name>` (or `--all` after all profile windows are closed).
3. Verify: `claude-profiles doctor` says all good.

### Move a project folder and keep its chats
1. Ask for the old and new folder.
2. Ask the person to quit Claude Desktop for the profile that holds those chats, and to close any terminal where Claude Code is running inside that folder (the tool refuses while either is open). It also refuses to move a folder to another disk (the person can move it themselves in Finder, then you run the same command with `--refs-only`), and it may warn about other programs that sit in the folder, like a terminal. `--force` skips the running-program checks: never use it on your own.
3. Dry run: `claude-profiles move OLD NEW`. Read the numbers back to the person ("3 conversations will follow, 1 transcript folder renamed") **and every `note:` line**. A note that some transcript folders "match no existing sub-folder; left untouched" is usually a deleted sub-folder or a similarly named neighbour (`site-v2`); it is harmless, but tell the person and ask if they expected it. A note about emoji or very long paths means the transcript folders will not be renamed; say so. A note "is shared with another folder" means two folders with non-Latin names share one transcript folder; only the moved folder's sessions are taken out, and that is correct. A note "profile changes" means the conversations will stay in the old profile's history while the new place uses another profile: tell the person and let them decide.
4. On a clear yes: `claude-profiles move OLD NEW --apply`. Save the printed backup path and the undo command for the person.
5. Verify: reopen the profile and ask them to confirm the chats are listed. If a chat does not appear, restart the app once. If something is wrong: `claude-profiles move --undo <backup folder>`.

### Use folders I already have (adopt)
Only if the person already runs Claude Desktop with its own data and config folders: `claude-profiles add <name> --data-dir "<absolute path>" --config-dir "<absolute path>"`. A folder can belong to only one profile, and the default Claude's own data folder is refused.

### Remove a profile
1. Ask if they want to keep their data (default) or trash it (`--purge`).
2. The profile's window must be closed. `claude-profiles remove <name>` (add `--purge` only if they asked for it). If the profile adopted existing folders, the tool lists them and wants the person to type the profile name. Because you usually have no terminal, either ask the person to run that one command themselves in Terminal, or show them the folders and, **only after an explicit yes**, run it with `--yes`.
3. Verify: `claude-profiles list`.

### Something is wrong
1. `claude-profiles doctor`. Quote the `FAIL` lines to the person and apply the fix each one names (usually `update <name>`, after the window is closed).
2. Sign-in opens the wrong window: `claude-profiles router status`; if it is not installed or not running, offer `router install`.
3. `claude` says command not found: the Claude Code `claude` command is not installed or not on the PATH. That is a separate tool; help the person install it from Anthropic's instructions, or set `CLAUDE_BIN`.
4. Still stuck: ask the person to copy the output of `claude-profiles doctor` (it holds no passwords), your macOS version and the Claude Desktop version into a [GitHub issue](https://github.com/khulyy/claude-profiles/issues), after removing anything private.

## What it cannot do (say so honestly)

- No graphical interface.
- It does not share chats between profiles. Separate accounts have separate history.
- It does not change, bypass or share usage limits, and must not be used to do so. Use accounts the person owns.
- Intel Macs and macOS versions before 26 are untested. Claude Desktop updates can break it; `doctor` tells quickly.
- `move` edits file formats that Claude does not document. That is why it backs up and verifies. For unusual folder names (emoji, or very long paths) it may skip renaming the transcript folder and says so; report that to the person instead of hiding it.

## How to talk to the person (examples)

- Good: "I'll create a second Claude window for your work account. It will not touch your current Claude. OK to go ahead?"
- Good: "That command only looks, it changes nothing."
- Bad: "Running `add` with `--data-dir` will set CLAUDE_CONFIG_DIR for the bundle." (too technical)
- When a command prints a long result, summarise it in one sentence and offer the details.
- If the person seems unsure, stop and offer the safest option (a dry run, or doing nothing).

## If you are changing the code

- Read [CONTRIBUTING.md](CONTRIBUTING.md) and [docs/how-it-works.md](docs/how-it-works.md) first.
- Layout: `bin/claude-profiles` is a thin entry point and dispatcher; command code lives in `lib/sh/*.sh` (see "Code layout" in CONTRIBUTING.md for which module holds what); `lib/move-project.py` (Python 3, standard library only) implements `move`, and gets profile folders from the shell (`CLAUDE_PROFILES_DIRS`), so only the shell modules read a profile's `meta` file; `lib/router/main.swift` is the link router; `lib/tint-icon.swift` tints icons; `tests/` holds the tests.
- The shell code must run on the stock macOS **bash 3.2** (no associative arrays, no `${var,,}`, no `mapfile`).
- Never delete user data: destructive actions go to the Trash. Never log secrets; the router must not write `claude://` links.
- Do not add Anthropic software, icons or other assets to this repository.
- Code, comments, docs and commit messages are in English. Do not commit personal data (names, emails, home paths).
- Run before proposing a change: `bash -n bin/claude-profiles lib/sh/*.sh install.sh tests/run.sh`, `zsh -n lib/shell.zsh`, `shellcheck -x bin/claude-profiles lib/sh/*.sh install.sh tests/run.sh` (if installed), `python3 tests/test_move.py`, and `tests/run.sh` if Claude Desktop is installed (it runs in a throwaway `HOME`). CI runs the static checks on Linux and the rest on macOS.
- Update `README.md` and `CHANGELOG.md` when behavior changes.
