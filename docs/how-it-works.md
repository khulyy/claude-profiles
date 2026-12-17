# How it works

Three small ideas, all on stock macOS tools.

## 1. One profile = one patched copy of Claude.app

`claude-profiles add work` does this:

1. Clones `/Applications/Claude.app` to `~/Applications/Claude Work.app` (`cp -Rc`, an APFS clone).
2. Renames `Contents/MacOS/Claude` to `Claude.real` and drops a tiny launcher in its place:

   ```bash
   #!/bin/bash
   DIR="$(cd "$(dirname "$0")" && pwd)"
   export CLAUDE_CONFIG_DIR=~/.claude-profiles/profiles/work/config
   unset ANTHROPIC_API_KEY
   exec "$DIR/Claude.real" --user-data-dir="~/Library/Application Support/Claude-work" "$@"
   ```

   `--user-data-dir` is the standard Electron switch for "use a different data folder", which is what separates the login and app state. `CLAUDE_CONFIG_DIR` does the same for the Claude Code that is embedded in the app, so its history and settings are per-profile too.
3. Gives the bundle its own identifier (`com.anthropic.claudefordesktop.work`) and display name, so macOS treats it as a separate app (own Dock icon, own windows).
4. Removes the `claude://` URL scheme from its `Info.plist`, so only the router claims it.
5. Optionally recolors the icon (`lib/tint-icon.swift`, Core Image hue rotation).
6. Re-signs ad hoc (`codesign --force --deep --sign -`), because steps 2–5 invalidate the original signature.

State lives in `~/.claude-profiles/profiles/<name>/` (`meta` plus `config/`). The original Claude.app is only read.

## 2. Folder → profile mapping for the terminal

`~/.claude-profiles/map.tsv` holds `<folder>\t<profile>` lines. `claude-profiles auto` finds the longest folder prefix of the current directory, sets `CLAUDE_CONFIG_DIR` to that profile's `config/`, and execs the real `claude`. The zsh function `claude` just calls it.

## 3. The link router

Claude Desktop finishes sign-in through a `claude://…` link. macOS gives that scheme to exactly one app, so with several profiles the link often reaches the wrong window.

`lib/router/main.swift` is a background app (no Dock icon) that:

- owns the `claude://` scheme and takes it back if a Claude app re-registers itself,
- remembers which profile you activated last (`NSWorkspace` activation notifications),
- forwards each incoming link to that profile's app.

It never logs link contents (they contain one-time codes), only "forwarded a link to <profile>". `claude-profiles router install` compiles it with `swiftc`, signs it ad hoc, and runs it as a launch agent.

## 4. Moving a project

Conversations are keyed by absolute folder path: `cwd` (and related fields) in each profile's `claude-code-sessions/**/local_*.json`, the transcript folder `<config>/projects/<path with every non-alphanumeric character replaced by '-'>`, and the `projects` map in `.claude.json`. `claude-profiles move` (`lib/move-project.py`, Python 3 standard library) plans every edit first, backs up the files it will touch, moves the folder, applies the edits, re-reads the result and rolls back on any mismatch. Where each profile keeps its data and config is read by the shell code (`claude-profiles move` passes the folders in `CLAUDE_PROFILES_DIRS`), so adopted folders are found too and the profile files have one reader.

## Code layout

The command is a thin script that loads small modules from `lib/sh/` (see [CONTRIBUTING.md](../CONTRIBUTING.md#code-layout)). Profile state is a plain `meta` file per profile, read only by the shell modules. `lib/move-project.py` gets the folders it needs from the shell, so a new `meta` key never has to be taught to Python.

## What can break

Everything here leans on Claude Desktop behaving as it does today: the bundle layout, the data/config switches, the URL scheme. `claude-profiles doctor` checks the invariants and says which command repairs each one.
