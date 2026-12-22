# shellcheck shell=bash
# SPDX-License-Identifier: MIT
# claude-profiles: configuration and small shared helpers
# Sourced by bin/claude-profiles; not meant to be run on its own.
# shellcheck disable=SC2034  # the settings below are used by the other modules

# Error handling: die() ends the whole script. Inside $( ) or ( ) it only ends that
# subshell, so callers there add `|| exit 1`.

# ---- configuration (every path can be overridden, mostly for tests) --------
HOME_DIR="${CLAUDE_PROFILES_HOME:-$HOME/.claude-profiles}"
APPS_DIR="${CLAUDE_PROFILES_APPS_DIR:-$HOME/Applications}"
SOURCE_APP="${CLAUDE_PROFILES_SOURCE_APP:-/Applications/Claude.app}"
DATA_ROOT="${CLAUDE_PROFILES_DATA_ROOT:-$HOME/Library/Application Support}"
MAP_FILE="$HOME_DIR/map.tsv"
ROUTER_NAME="Profile Link Router"
ROUTER_ID="dev.claude-profiles.router"
LSREGISTER="/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister"

# ---- small helpers ----------------------------------------------------------
die()  { printf 'error: %s\n' "$*" >&2; exit 1; }
warn() { printf 'warning: %s\n' "$*" >&2; }
say()  { printf '%s\n' "$*"; }

plist_get() { [ -f "$1" ] || return 1; /usr/libexec/PlistBuddy -c "Print :$2" "$1" 2>/dev/null; }
plist_set() {
  /usr/libexec/PlistBuddy -c "Set :$2 $3" "$1" >/dev/null 2>&1 ||
    /usr/libexec/PlistBuddy -c "Add :$2 string $3" "$1" >/dev/null
}

valid_name() {
  case "$1" in
    ""|default|-*|*[!a-z0-9-]*) return 1 ;;
  esac
  return 0
}

title_from_name() {
  printf '%s' "$1" | tr '-' ' ' |
    awk '{for(i=1;i<=NF;i++) $i=toupper(substr($i,1,1)) substr($i,2)} 1'
}

profile_dir()    { printf '%s/profiles/%s' "$HOME_DIR" "$1"; }
profile_exists() { [ -f "$(profile_dir "$1")/meta" ]; }
meta_get()       { sed -n "s/^$2=//p" "$1/meta" 2>/dev/null | head -1; }
meta_set() { # <profile dir> <key> <value>: replace the key, or add it
  local tmp; tmp="$(mktemp)"
  { grep -v "^$2=" "$1/meta"; printf '%s=%s\n' "$2" "$3"; } > "$tmp" && mv "$tmp" "$1/meta"
}
profile_config() { # <profile dir> -> the Claude Code config dir (own folder unless the profile adopted another)
  local c; c="$(meta_get "$1" config_dir)"
  [ -n "$c" ] || c="$1/config"
  printf '%s' "$c"
}

list_profiles() {
  local d
  for d in "$HOME_DIR"/profiles/*/; do
    [ -f "${d}meta" ] && basename "$d"
  done
}

is_running() { pgrep -f -- "$1/Contents/MacOS/" >/dev/null 2>&1; }

app_version() { plist_get "$1/Contents/Info.plist" CFBundleShortVersionString; }

need_source_app() {
  [ -d "$SOURCE_APP" ] ||
    die "Claude Desktop not found at $SOURCE_APP (set CLAUDE_PROFILES_SOURCE_APP to override)"
}

confirm_name() { # <name> <yes-flag>: unless --yes, make the user type the profile name
  [ "$2" -eq 1 ] && return 0
  [ -t 0 ] || die "this needs a typed confirmation, but there is no terminal; pass --yes to confirm"
  local answer
  printf 'Type the profile name (%s) to continue: ' "$1" >&2
  read -r answer
  [ "$answer" = "$1" ]
}

resolve_dir() { ( cd "$1" 2>/dev/null && pwd -P ); }
