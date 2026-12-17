# Changelog

All notable changes are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Changed
- Split the 600-line main script into `lib/sh/*.sh` modules behind a thin `bin/claude-profiles`. No behavior change.
- Map and meta-file rewrites go through single helpers (`map_drop`, `meta_set`).

### Added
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
