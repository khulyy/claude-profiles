# Changelog

All notable changes are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Fixed
- `--color` works again with newer Claude Desktop builds: they name their icon in `Assets.car`, which macOS preferred over the tinted `.icns`, so the Dock icon stayed orange. A rebuilt app also makes macOS drop the icon it remembered for that path.
- `update --help` printed "unknown profile: --help".
- `list` printed a PlistBuddy message instead of `missing` when a profile's app had been moved or deleted.
- `move` now finds transcript folders of sub-folders at any depth (it used to stop at 3 levels) and reports the ones it cannot match instead of skipping them silently.
- `move` stops when Claude Code is running inside the folder (it only checked Claude Desktop before) and warns about other programs.
- `move` handles renames that only change letter case, and refuses moves across disks instead of risking a half-finished copy.
- `move` no longer renames transcript folders for paths with emoji or over 200 characters (the naming is unverified); it says so.
- `remove --purge` of a profile with adopted folders lists them and asks for the profile name first (`--yes` to skip).
- Test suite no longer leaks open files.

### Changed
- `move` gets profile folders from the shell instead of re-reading the profile files.
- Split the 600-line main script into `lib/sh/*.sh` modules behind a thin `bin/claude-profiles`. No behavior change.
- Map and meta-file rewrites go through single helpers (`map_drop`, `meta_set`).

### Added
- `update <name> --color <color>` changes one profile's icon color while rebuilding it (`none` gives the original icon back).
- Docs: what the "Couldn't install the update" box in a profile window means and the order to update in (original Claude first, then the profile), and how to bring a hand-made profile app under `claude-profiles`.
- `move` can put a project inside a new group folder, including a folder inside itself (`~/work/site` to `~/work/site/web`): it renames the folder through a temporary name and undo works from any point.
- `move` splits a transcript folder that Claude shares between two folders. Claude turns every non-Latin letter into `-`, so two Arabic (or other non-Latin) folder names of the same length end up in one transcript folder. `move` now reads the conversation records and moves only the sessions of the folder being moved, leaving the other folder's sessions where they are.
- `move` warns when the folder is moved to a place that the map gives to another profile, because its old conversations stay in the first profile's history.
- `AGENTS.md` (instructions for AI assistants: rules, commands, playbooks), `CLAUDE.md` pointing to it, `llms.txt`, and `docs/for-beginners.md` with copy-paste prompts for people with no technical background.
- README illustrations in `docs/images/` (hero, terminal, `move` diagram, animation). They are drawn illustrations of the idea, not screenshots; the project has no GUI.
- `move <old> <new>`: move a project folder and keep its Claude conversations attached (dry run by default, backup, check, rollback, `--undo`).
- `add --data-dir` and `add --config-dir` to adopt existing Claude Desktop and Claude Code folders. Profiles now record `config_dir` in their `meta` file; older profiles keep working.

## [0.1.0] - 2026-12-17

### Added
- `add`, `list`, `open`, `update`, `remove` for Claude Desktop profiles (own login, data and Dock icon).
- Icon tinting with `--color`.
- Folder to profile mapping (`map`, `unmap`, `which`) and the `claude` shell function.
- `run` and `auto` for Claude Code under a profile.
- `router` for forwarding `claude://` sign-in links to the profile in use.
- `isolate` (experimental) for per-project connector isolation.
- `doctor` and a sandboxed end-to-end test suite.
