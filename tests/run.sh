#!/bin/bash
# SPDX-License-Identifier: MIT
# Sandboxed end-to-end test. Uses a throwaway HOME, never touches your real
# profiles, apps, login items or the claude:// handler. Needs Claude.app installed.
#   tests/run.sh
set -u

ROOT="$(cd -P "$(dirname "$0")/.." && pwd)"
CP="$ROOT/bin/claude-profiles"
SRC="${CLAUDE_PROFILES_SOURCE_APP:-/Applications/Claude.app}"
[ -d "$SRC" ] || { echo "skip: $SRC not found"; exit 0; }

T="$(mktemp -d /tmp/claude-profiles-test.XXXXXX)"
trap 'rm -rf "$T"' EXIT
export HOME="$T/home"; mkdir -p "$HOME" "$T/bin" "$T/proj/a/sub" "$T/proj/b"
export CLAUDE_PROFILES_SOURCE_APP="$SRC"
printf '#!/bin/sh\necho "CFG=${CLAUDE_CONFIG_DIR:-unset} KEY=${ANTHROPIC_API_KEY:-unset} ARGS=$*"\n' > "$T/bin/claude"
chmod +x "$T/bin/claude"
export PATH="$T/bin:$PATH" ANTHROPIC_API_KEY=secret

pass=0; fail=0
check() { # <description> <command...>
  local d="$1"; shift
  if "$@" >/dev/null 2>&1; then pass=$((pass + 1)); printf 'ok    %s\n' "$d"
  else fail=$((fail + 1)); printf 'FAIL  %s\n' "$d"; fi
}
has() { grep -q -- "$1" <<<"$2"; }

APP_W="$HOME/Applications/Claude Work.app"

"$CP" add work --color blue >/dev/null
check "add creates the app"            test -d "$APP_W"
check "launcher replaces executable"   test -f "$APP_W/Contents/MacOS/Claude.real"
check "launcher sets the config dir"   grep -q "CLAUDE_CONFIG_DIR=" "$APP_W/Contents/MacOS/Claude"
check "own bundle id"                  test "$(/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' "$APP_W/Contents/Info.plist")" = "com.anthropic.claudefordesktop.work"
check "signature is valid"             codesign --verify --deep "$APP_W"
check "tinted icon is not overridden"  bash -c "! /usr/libexec/PlistBuddy -c 'Print :CFBundleIconName' '$APP_W/Contents/Info.plist'"
check "doesn't claim claude://"        bash -c "! /usr/libexec/PlistBuddy -c 'Print :CFBundleURLTypes' '$APP_W/Contents/Info.plist' | grep -qw claude"
check "source app untouched"           test -f "$SRC/Contents/MacOS/Claude"
check "duplicate name is refused"      bash -c "! '$CP' add work"
check "reserved name is refused"       bash -c "! '$CP' add default"
check "bad name is refused"            bash -c "! '$CP' add 'Bad Name'"
check "list shows the profile"         bash -c "'$CP' list | grep -q '^work'"

"$CP" map "$T/proj" work >/dev/null
check "map: inherited by subfolders"   test "$("$CP" which "$T/proj/a/sub")" = "work"
"$CP" add personal >/dev/null
"$CP" map "$T/proj/a" personal >/dev/null
check "map: longest prefix wins"       test "$("$CP" which "$T/proj/a/sub")" = "personal"
check "map: sibling keeps parent"      test "$("$CP" which "$T/proj/b")" = "work"
check "unmapped folder is default"     test "$("$CP" which "$T")" = "default"

out="$(cd "$T/proj/b" && "$CP" auto hello 2>/dev/null)"
check "auto: sets CLAUDE_CONFIG_DIR"   has "profiles/work/config" "$out"
check "auto: drops ANTHROPIC_API_KEY"  has "KEY=unset" "$out"
out="$("$CP" run default x)"
check "run default: no config dir"     has "CFG=unset" "$out"

"$CP" isolate "$T/proj/b" >/dev/null
check "isolate writes settings"        grep -q disableClaudeAiConnectors "$T/proj/b/.claude/settings.local.json"
check "isolate writes .mcp.json"       test -f "$T/proj/b/.mcp.json"

"$CP" update work >/dev/null
check "update keeps one source_version" test "$(grep -c '^source_version=' "$HOME/.claude-profiles/profiles/work/meta")" = 1
check "update keeps the app valid"     codesign --verify --deep "$APP_W"
check "update keeps the color"         grep -q '^color=blue$' "$HOME/.claude-profiles/profiles/work/meta"
"$CP" update work --color green >/dev/null
check "update --color records the color" grep -q '^color=green$' "$HOME/.claude-profiles/profiles/work/meta"
check "update --color keeps the app valid" codesign --verify --deep "$APP_W"
check "update --color needs one profile" bash -c "! '$CP' update --color red"
check "update --color refuses a bad color" bash -c "! '$CP' update work --color nope"
check "doctor is clean"                "$CP" doctor

# adopting existing folders
APP_A="$HOME/Applications/Claude Adopted.app"
mkdir -p "$T/old-data/claude-code-sessions" "$T/old-cfg"
"$CP" add adopted --data-dir "$T/old-data" --config-dir "$T/old-cfg" >/dev/null
check "adopt: launcher uses the given data dir"   grep -q "user-data-dir=$T/old-data" "$APP_A/Contents/MacOS/Claude"
check "adopt: launcher uses the given config dir" grep -q "CLAUDE_CONFIG_DIR=$T/old-cfg" "$APP_A/Contents/MacOS/Claude"
check "adopt: meta records both folders"          grep -q "config_dir=$T/old-cfg" "$HOME/.claude-profiles/profiles/adopted/meta"
check "adopt: no new data folder is created"      test ! -d "$HOME/Library/Application Support/Claude-adopted"
out="$("$CP" run adopted x)"
check "adopt: run uses the given config dir"      has "CFG=$T/old-cfg" "$out"
check "adopt: same data dir twice is refused"     bash -c "! '$CP' add other --data-dir '$T/old-data'"
check "adopt: same config dir twice is refused"   bash -c "! '$CP' add other --config-dir '$T/old-cfg'"
check "adopt: relative path is refused"           bash -c "! '$CP' add rel --data-dir relative/dir"
check "adopt: default's data folder is refused"   bash -c "! '$CP' add dd --data-dir '$HOME/Library/Application Support/Claude'"
"$CP" update adopted >/dev/null
check "adopt: update keeps the config dir"        grep -q "CLAUDE_CONFIG_DIR=$T/old-cfg" "$APP_A/Contents/MacOS/Claude"
check "adopt: doctor is clean"                    "$CP" doctor
check "adopt: --purge asks first (no terminal, no --yes: refused)"  bash -c "! '$CP' remove adopted --purge </dev/null"
check "adopt: the refused purge removed nothing"  test -d "$T/old-cfg" -a -d "$HOME/Applications/Claude Adopted.app"
"$CP" remove adopted --purge --yes >/dev/null
check "adopt: purge --yes trashes the adopted folders"  test ! -d "$T/old-cfg"

# move a project folder (map entry follows; conversations are covered by tests/test_move.py)
mkdir -p "$T/mv/old/sub"
"$CP" map "$T/mv/old" work >/dev/null
check "move: dry run changes nothing"             bash -c "'$CP' move '$T/mv/old' '$T/mv/new' && test -d '$T/mv/old' && test ! -e '$T/mv/new'"
check "move: --apply succeeds"                    "$CP" move "$T/mv/old" "$T/mv/new" --apply
check "move: the folder moved"                    test -d "$T/mv/new/sub" -a ! -e "$T/mv/old"
check "move: the map entry followed"              test "$("$CP" which "$T/mv/new")" = "work"
check "move: undo puts it back"                   bash -c "'$CP' move --undo \"\$(ls -d '$HOME'/.claude-profiles/backups/move-* | head -1)\" && test -d '$T/mv/old'"

"$CP" remove personal >/dev/null
check "remove deletes the app"         test ! -d "$HOME/Applications/Claude Personal.app"
check "remove keeps the data"          test -d "$HOME/.claude-profiles/profiles/personal/config"
check "remove drops its map entries"   bash -c "! grep -q personal '$HOME/.claude-profiles/map.tsv'"
"$CP" remove work --purge >/dev/null
check "purge moves CLI home to Trash"  bash -c "ls '$HOME/.Trash' | grep -q claude-profiles-work-cli-home"

echo
echo "$pass passed, $fail failed"
[ $fail -eq 0 ]
