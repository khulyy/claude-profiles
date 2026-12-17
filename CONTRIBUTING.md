# Contributing

Thanks for helping. This is a small project; keep changes small and focused.

## Ground rules

- macOS only, zsh integration only (for now).
- `bin/claude-profiles` must keep working on the stock bash 3.2 that ships with macOS: no associative arrays, no `${var,,}`, no `mapfile`.
- Never delete user data. Anything destructive goes to the Trash, never `rm`.
- Never log secrets. The link router must not write `claude://` URLs anywhere (they carry one-time sign-in codes).
- Do not add Anthropic software, icons or other assets to this repository. Profiles are always built locally from the user's own installation.
- Code, comments, docs and commit messages are in English.

## Code layout

```
bin/claude-profiles   thin entry point: finds the repo, loads the modules, dispatches commands
lib/sh/common.sh      configuration, die/warn/say, small helpers (meta files, plist, paths)
lib/sh/appbuild.sh    building a profile app: icon tint, patching, APFS clone, re-sign
lib/sh/profiles.sh    add, update, list, open, remove
lib/sh/map.sh         folder -> profile mapping
lib/sh/run.sh         run/auto (Claude Code under a profile), move, isolate
lib/sh/router.sh      the claude:// link router (install, uninstall, status)
lib/sh/doctor.sh      health checks
lib/move-project.py   `move` (Python 3, standard library only)
lib/router/, lib/tint-icon.swift   the two small Swift tools
```

New commands go in the module that fits, plus one line in `bin/claude-profiles` (usage text and dispatch).

## Development

```bash
git clone https://github.com/khulyy/claude-profiles.git
cd claude-profiles
tests/run.sh        # sandboxed end-to-end test, needs Claude Desktop installed
python3 tests/test_move.py   # `move` on made-up data, no Claude needed
```

The test suite runs in a throwaway `HOME` and never touches real profiles or the `claude://` handler. Please keep it that way, and add a check for every behavior you add or fix.

Useful checks before opening a PR:

```bash
bash -n bin/claude-profiles lib/sh/*.sh install.sh tests/run.sh
zsh -n lib/shell.zsh
shellcheck -x bin/claude-profiles lib/sh/*.sh install.sh tests/run.sh   # if installed
python3 tests/test_move.py
```

## Pull requests

- One topic per PR, with a short description of what changed and why.
- Update `README.md` and `CHANGELOG.md` when behavior changes.
- Say which macOS and Claude Desktop versions you tested on.

## Reporting bugs

Open an issue and include the output of `claude-profiles doctor`, your macOS version and your Claude Desktop version. Remove anything private first.

## License

By contributing you agree that your contributions are licensed under the MIT License.
