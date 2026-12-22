# claude-profiles

[![CI](https://github.com/khulyy/claude-profiles/actions/workflows/ci.yml/badge.svg)](https://github.com/khulyy/claude-profiles/actions/workflows/ci.yml)
[![macOS](https://github.com/khulyy/claude-profiles/actions/workflows/macos.yml/badge.svg)](https://github.com/khulyy/claude-profiles/actions/workflows/macos.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Platform: macOS](https://img.shields.io/badge/platform-macOS-lightgrey.svg)](#install)

Run several Claude accounts **side by side** on one Mac. No more signing out and back in.

<p align="center">
  <img src="docs/images/hero.png" alt="Illustration: three Claude Desktop windows side by side, one per profile, with one Dock icon each" width="860">
</p>

> **About the pictures in this README.** `claude-profiles` is a **command-line tool; it has no graphical interface** (yet, see [Limitations](#limitations-please-read)). The pictures are drawn **illustrations of the idea**, not screenshots of this project. The windows stand for Claude Desktop windows, one per profile, which is what the tool sets up; the letter icons and the sample conversation titles are made up. The terminal output shown in the animation and the terminal picture is real, shortened.

Each profile is its own copy of Claude Desktop with its own login, its own data and its own Dock icon (tinted so you can tell them apart). The terminal side (Claude Code) follows along: a folder can be tied to a profile, and `claude` picks the right account by itself.

> Unofficial community tool. Not affiliated with, endorsed by, or supported by Anthropic. "Claude" is a trademark of Anthropic. This project distributes **no** Anthropic software: it builds local copies from the Claude Desktop you installed yourself. Use it for accounts you own (work, personal, a client's); it does not and cannot get around any usage limit.

## What you get

- **Several Claude Desktop windows at once**, each signed in to a different account.
- **Tinted icons** (`--color blue`) so the Dock stays readable.
- **Folder → account mapping** for the terminal. Work in `~/work/acme` and `claude` uses the "acme" account; no flags, no env vars.
- **Move a project folder without losing its conversations** (`claude-profiles move`).
- **Adopt a setup you already have** (`add --data-dir … --config-dir …`) instead of starting over.
- **A link router** so the sign-in redirect (`claude://…`) lands in the window you were using, not a random one.
- **`doctor`** to check versions, signatures and wiring, and **`update`** to rebuild profiles after Claude Desktop updates.

macOS only. Needs Claude Desktop in `/Applications`. Tested on macOS 26 (Apple Silicon) with Claude Desktop 19.28495.1; Intel and older macOS versions are untested.

## Install

```bash
git clone https://github.com/khulyy/claude-profiles.git
cd claude-profiles
./install.sh
```

This links `claude-profiles` into `~/.local/bin` and adds one block to your `~/.zshrc`. Open a new terminal afterwards. `./install.sh --uninstall` reverses it; your profiles are never touched by the installer.

The link router and icon tinting need the Xcode Command Line Tools (`xcode-select --install`).

## Quick start

<p align="center">
  <img src="docs/images/demo.gif" alt="Terminal animation: claude-profiles add, map, the claude command picking the profile, and move" width="760">
</p>

```bash
claude-profiles add work --color blue        # creates "Claude Work.app" in ~/Applications
claude-profiles add personal --color green
claude-profiles router install               # sign-in links go to the right window (recommended)
claude-profiles open work                    # sign in once; it remembers
```

For the terminal:

<p align="center">
  <img src="docs/images/terminal.png" alt="Terminal: claude-profiles add work, map ~/work work, then claude in ~/work/acme prints [claude profile: work]" width="760">
</p>

```bash
claude-profiles map ~/work work
claude-profiles map ~/play personal
cd ~/work/acme && claude                     # runs as "work"  → prints [claude profile: work]
claude-work                                  # or call a profile explicitly
claude-profiles which                        # who owns this folder?
```

## Not technical? Let an AI assistant do it

You can use `claude-profiles` without typing commands yourself. Give any AI assistant (one that runs commands on your Mac, or a chat assistant that tells you what to paste) this prompt:

```text
I am not technical. I want to use "claude-profiles"
(https://github.com/khulyy/claude-profiles) so I can use more than one
Claude account on my Mac at the same time. First read AGENTS.md from that
project and follow it exactly. Ask me what I want, one question at a time,
explain every step in simple words, and ask for my yes before anything that
changes or deletes something. Never ask me for passwords.
```

[`AGENTS.md`](AGENTS.md) is the instruction file written for the assistant (rules, commands, playbooks). The [beginner's guide](docs/for-beginners.md) has more prompts for common tasks.

## Commands

| Command | What it does |
|---|---|
| `add <name> [--title T] [--color C] [--data-dir D] [--config-dir D]` | Create a profile. Colors: red yellow green teal blue purple pink gray, or hue degrees. `--data-dir` / `--config-dir` adopt existing folders (see below). |
| `list` | Profiles, versions, running state. |
| `open <name\|default>` | Open that profile's Claude Desktop. |
| `update [name…\|--all]` | Rebuild from the current Claude.app (keeps login, data and icon color). Quit the profile first. |
| `update <name> --color C` | Same, and change that profile's icon color (`none` for the original icon). |
| `remove <name> [--purge [--yes]]` | Remove the app. Data is kept unless `--purge`, which moves it to the Trash (adopted folders need you to type the profile name, or `--yes`). |
| `run <name\|default> [args]` | Run the `claude` CLI as a profile. |
| `auto [args]` | Run `claude` as the profile mapped to the current folder (what the `claude` shell function calls). |
| `map <folder> <name>` / `unmap <folder>` / `which [folder]` | Folder ↔ profile mapping. The longest matching folder wins. |
| `move <old> <new> [--apply] [--refs-only] [--undo DIR]` | Move a project folder and keep every Claude conversation attached to it. Dry run unless `--apply`. Needs `python3`. |
| `isolate [folder]` | Experimental. Turns off account-wide connectors for one project and creates its own `.mcp.json`. |
| `router install\|uninstall\|status` | The `claude://` link router. |
| `doctor` | Checks everything, tells you what to run to fix it. |

`default` is your original Claude Desktop and `~/.claude`; it is never modified.

Shell: `claude` (auto-picks by folder), `claude-<name>` (one per profile), `claude-as <name>`. Set `CLAUDE_PROFILES_NO_WRAP=1` before the integration loads if you'd rather keep your own `claude`.

Environment: `CLAUDE_BIN` (path to the CLI), `CLAUDE_PROFILES_HOME` (default `~/.claude-profiles`), `CLAUDE_PROFILES_KEEP_API_KEY=1` (by default `ANTHROPIC_API_KEY` is removed so an exported key can't silently override the account login).

## Adopting an existing setup

If you already run Claude Desktop with its own `--user-data-dir` and its own `CLAUDE_CONFIG_DIR`, point a profile at them instead of creating new folders:

```bash
claude-profiles add work --data-dir "$HOME/Library/Application Support/Claude-Work" \
                         --config-dir "$HOME/.claude-work"
```

If an app called `Claude <Title>.app` is already in `~/Applications` (for example one you built by hand), move it to the Trash first, and pass `--color` if its icon was tinted.

Nothing is copied or moved. The folders are used as they are, a folder can belong to only one profile, and `--data-dir` can't be the default Claude's own folder. `remove --purge` moves adopted folders to the Trash like any other profile's data, but because they existed before the profile it first lists them and makes you type the profile name (or pass `--yes`).

## Moving a project

Claude remembers each conversation by the absolute path of its folder. If you move the folder by hand, the conversations stay behind. Let `move` do both:

<p align="center">
  <img src="docs/images/move.png" alt="Illustration: a project folder moves from site-old to site and its three conversations follow" width="760">
</p>

```bash
claude-profiles move ~/old/place/site ~/work/site            # dry run: shows what would change
claude-profiles move ~/old/place/site ~/work/site --apply    # quit Claude Desktop first
claude-profiles move ~/old/place/site ~/work/site --apply --refs-only   # you already moved the folder
claude-profiles move --undo ~/.claude-profiles/backups/move-<time>
```

It rewrites the paths in every profile's conversation records, renames the matching transcript folders under `projects/`, updates `.claude.json` and your folder map, backs up everything it edits, checks the result and rolls back if anything is wrong. **It stops** while the affected Claude Desktop is running, and while a Claude Code session has the folder as its working directory (`--force` overrides). Other programs that sit in the folder, like a terminal, only get a warning, because they may break when it moves. It also stops if the new place is on another disk or volume (move the folder yourself, then use `--refs-only`).

The new place may be **inside the old one** (`move ~/work/site ~/work/site/web`), which is how you turn a project into a group of projects. If Claude keeps two folders' sessions in one transcript folder (it happens with folder names in Arabic or any non-Latin script, because every such letter becomes `-`), only the moved folder's sessions are taken out of it. If the map would give the new place to a different profile, the dry run says so, because the old conversations stay in the first profile's history.

**What it does not do, exactly:**

- It matches transcript folders to real sub-folders at any depth (it skips `node_modules`, `.git`, `.venv`, `dist`, `build` and similar, and stops after 50,000 sub-folders). Transcript folders that start like your project's but match nothing on disk (a sub-folder you deleted, or a sibling such as `site-v2`) are listed in the dry run and left alone, because their names alone can't tell which they are.
- If the old or new path contains emoji or is longer than 200 characters, it does **not** rename transcript folders, because Claude's naming for such paths is unverified here. Conversation records, `.claude.json` and the map are still updated, and the dry run says so.
- The text inside transcript `.jsonl` files is not rewritten.
- Renaming a folder only by letter case (`Site` to `site`) works.

**What was checked against real data:** on the author's machine (Claude Desktop 19.28495.1, Claude Code 2.1.347) the folder-naming rule found the transcript folder for 101 of 101 conversation records, including Arabic folder names. Claude does not document these formats, so a Claude update can change them: read the dry run and keep the backup.

## After Claude Desktop updates

Profile apps are copies, so they don't update themselves, and the update button inside a profile's window can't work. When a newer Claude is out, a profile may show **"Couldn't install the update … Could not locate update bundle for com.anthropic.claudefordesktop.<name>"**. That box is harmless: click OK, then:

1. Update the original Claude (quit it and open it again, or Claude > Check for Updates).
2. Quit the profile's window.
3. Rebuild the profile:

```bash
claude-profiles doctor          # shows which profiles are outdated
claude-profiles update work     # one profile; or --all once every profile window is closed
```

Login, data and the icon color are kept. To change a profile's color later: `claude-profiles update work --color blue`. If the Dock keeps showing the old icon, remove it from the Dock and add the app again from `~/Applications`, or run `killall Dock`.

## Alternatives

Other people have solved the same problem. These are worth a look, and they may suit you better. Summaries are from each project's README as of 2026-12-17; check them for current details.

| Project | Approach | Notes |
|---|---|---|
| [claude-multi-desktop](https://github.com/jackson-cmd/claude-multi-desktop) | Launchers around the original Claude.app (`--user-data-dir`), no copy, no re-signing | MIT. Shares one `~/.claude` across accounts; adds a menu bar usage item. |
| [claude-multiprofile](https://github.com/jmdarre-v/claude-multiprofile) | AppleScript launchers; tinted APFS clones for colored profiles | MIT. npm install. Also covers Claude Code profiles (`CLAUDE_CONFIG_DIR`). |
| [claude-fix](https://github.com/sarhej/claude-fix) | AppleScript launchers, original app untouched | MIT. Optional `claude://` callback router. Homebrew install. |
| [Duplex](https://github.com/bnimit/duplex) | SwiftUI app that clones and re-signs Electron apps | Source-available, paid beyond the first instance. |

What this project does differently: separate Claude Code history per profile, the folder-to-profile mapping (`claude-profiles map`), a built-in `doctor`, and a link router in the same tool. The trade-off is that each profile is a re-signed copy of the app that needs `update` after Claude updates, which launcher-only tools avoid.

## Limitations (please read)

- **Copies, not forks.** Each profile is a ~700 MB clone of Claude.app (APFS clones, so the real extra disk use is small until files diverge). They need `update` after each Claude release.
- **Ad-hoc re-signing.** Changing the bundle invalidates Anthropic's signature, so profile apps are signed ad hoc on your machine. They run fine, but they are not notarized and macOS may show first-launch prompts (Keychain access, "Claude wants to access…"). Expect to approve them once per profile.
- **Relies on Claude Desktop internals** (`--user-data-dir`, `CLAUDE_CONFIG_DIR`, the bundle layout, the `claude://` scheme). A future Claude release can break it. `doctor` is there to tell you quickly.
- **The link router has been exercised in dry-run only** by the test suite; real sign-in forwarding depends on how macOS delivers URLs on your version. If sign-in opens the wrong window, run `claude-profiles router status` and open an issue.
- **Conversation history isn't shared** between profiles; that is how separate accounts work. Moving sessions between accounts is out of scope.
- **`move` edits files Claude does not document** and needs `python3` (included with the Xcode Command Line Tools).
- **`isolate` is experimental.** It relies on a settings key (`disableClaudeAiConnectors`) that may change or be ignored in some surfaces.
- **No graphical interface.** It is a command-line tool. A GUI may follow if enough people find the tool useful; nothing is promised.
- macOS only. The shell integration is zsh.

## Uninstall everything

```bash
claude-profiles remove work          # for each profile (add --purge to trash its data too)
claude-profiles router uninstall
./install.sh --uninstall
```

## Tests

`tests/run.sh` runs the whole flow in a throwaway `HOME` (real profile builds, signing, map, adopt, move, run, update, remove). It never touches your real profiles or the `claude://` handler. `python3 tests/test_move.py` tests `move` on made-up conversations and needs no Claude installation.

## How it works

See [docs/how-it-works.md](docs/how-it-works.md).

## License

MIT. Copyright (c) 2026 Khuly. See [LICENSE](LICENSE).

## Contributing and security

AI assistants: see [AGENTS.md](AGENTS.md) (also [llms.txt](llms.txt)). Everyone else: see [CONTRIBUTING.md](CONTRIBUTING.md), [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) and [SECURITY.md](SECURITY.md). Release notes are in [CHANGELOG.md](CHANGELOG.md).
