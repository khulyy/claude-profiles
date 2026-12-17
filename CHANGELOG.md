# Changelog

All notable changes are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.0] - 2026-12-17

### Added
- `add`, `list`, `open`, `update`, `remove` for Claude Desktop profiles (own login, data and Dock icon).
- Icon tinting with `--color`.
- Folder to profile mapping (`map`, `unmap`, `which`) and the `claude` shell function.
- `run` and `auto` for Claude Code under a profile.
- `router` for forwarding `claude://` sign-in links to the profile in use.
- `isolate` (experimental) for per-project connector isolation.
- `doctor` and a sandboxed end-to-end test suite.
