# shellcheck shell=bash
# SPDX-License-Identifier: MIT
# claude-profiles: running Claude Code under a profile, move, isolate
# Sourced by bin/claude-profiles; not meant to be run on its own.

# ---- running the CLI --------------------------------------------------------
exec_claude() { # <profile> args...
  local name="$1"; shift
  local bin="${CLAUDE_BIN:-claude}"
  command -v "$bin" >/dev/null 2>&1 || die "'$bin' not found on PATH (set CLAUDE_BIN to its full path)"
  if [ "$name" = default ]; then
    unset CLAUDE_CONFIG_DIR
  else
    CLAUDE_CONFIG_DIR="$(profile_config "$(profile_dir "$name")")"
    export CLAUDE_CONFIG_DIR
  fi
  [ -n "${CLAUDE_PROFILES_KEEP_API_KEY:-}" ] || unset ANTHROPIC_API_KEY
  exec "$bin" "$@"
}

cmd_run() {
  local name="${1:-}"; [ -n "$name" ] || die "usage: claude-profiles run <name|default> [claude args...]"
  shift
  [ "$name" = default ] || profile_exists "$name" || die "unknown profile: $name (see: claude-profiles list)"
  exec_claude "$name" "$@"
}

cmd_auto() {
  local dir p
  dir="$(resolve_dir "$PWD")" || dir="$PWD"
  p="$(lookup_profile "$dir")"
  if [ -n "$p" ] && [ "$p" != default ] && ! profile_exists "$p"; then
    warn "folder is mapped to '$p' which no longer exists; using default"; p=""
  fi
  [ -z "$p" ] || printf '[claude profile: %s]\n' "$p" >&2
  exec_claude "${p:-default}" "$@"
}

# ---- move a project folder and keep its conversations -----------------------
cmd_move() {
  python3 -c 'import sys' >/dev/null 2>&1 ||
    die "move needs python3 (install the Xcode Command Line Tools: xcode-select --install)"
  local dirs="" n pdir tab; tab="$(printf '\t')"
  for n in $(list_profiles); do
    pdir="$(profile_dir "$n")"
    dirs="$dirs$(meta_get "$pdir" data_dir)$tab$(profile_config "$pdir")
"
  done
  CLAUDE_PROFILES_HOME="$HOME_DIR" CLAUDE_PROFILES_DATA_ROOT="$DATA_ROOT" CLAUDE_PROFILES_DIRS="$dirs" \
    python3 "$ROOT/lib/move-project.py" "$@"
}

# ---- per-project isolation (experimental) -----------------------------------
cmd_isolate() {
  local d; d="$(resolve_dir "${1:-$PWD}")" || die "folder not found: ${1:-}"
  local f="$d/.claude/settings.local.json"
  mkdir -p "$d/.claude"
  if [ ! -s "$f" ] || [ "$(tr -d ' \t\r\n' < "$f")" = "{}" ]; then
    printf '{\n  "disableClaudeAiConnectors": true\n}\n' > "$f"
  else
    plutil -replace disableClaudeAiConnectors -bool true "$f" || die "could not edit $f (is it valid JSON?)"
    plutil -convert json -r "$f" >/dev/null 2>&1
  fi
  [ -f "$d/.mcp.json" ] || printf '{\n  "mcpServers": {}\n}\n' > "$d/.mcp.json"
  say "isolated: $d"
  say "  $f  -> disableClaudeAiConnectors: true"
  say "  $d/.mcp.json  -> put this project's own MCP servers here"
}
