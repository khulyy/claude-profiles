# shellcheck shell=bash
# SPDX-License-Identifier: MIT
# claude-profiles: health checks
# Sourced by bin/claude-profiles; not meant to be run on its own.

# ---- doctor -----------------------------------------------------------------
ok()   { printf '  ok    %s\n' "$*"; }
bad()  { printf '  FAIL  %s\n' "$*"; PROBLEMS=$((PROBLEMS + 1)); }
note() { printf '  note  %s\n' "$*"; }

cmd_doctor() {
  PROBLEMS=0
  say "claude-profiles $VERSION"
  [ "$(uname)" = Darwin ] && ok "macOS $(sw_vers -productVersion)" || bad "not macOS"
  local src_v=""
  if [ -d "$SOURCE_APP" ]; then src_v="$(app_version "$SOURCE_APP")"; ok "Claude Desktop $src_v at $SOURCE_APP"
  else bad "Claude Desktop not found at $SOURCE_APP"; fi
  command -v "${CLAUDE_BIN:-claude}" >/dev/null 2>&1 && ok "claude CLI on PATH" || note "no 'claude' CLI on PATH (only needed for terminal use)"
  command -v swiftc >/dev/null 2>&1 && ok "swiftc (needed for 'router install' and icon tinting)" || note "swiftc missing: no router, no tinted icons (xcode-select --install)"

  local n pdir app v
  for n in $(list_profiles); do
    say "profile '$n'"
    pdir="$(profile_dir "$n")"; app="$(meta_get "$pdir" app)"
    if [ ! -d "$app" ]; then bad "app missing: $app (run: claude-profiles update $n)"; continue; fi
    v="$(app_version "$app")"
    if [ -n "$src_v" ] && [ "$v" != "$src_v" ]; then bad "version $v, Claude Desktop is $src_v (run: claude-profiles update $n)"; else ok "version $v"; fi
    codesign --verify --deep "$app" >/dev/null 2>&1 && ok "signature valid" || bad "signature broken (run: claude-profiles update $n)"
    [ -f "$app/Contents/MacOS/$(plist_get "$app/Contents/Info.plist" CFBundleExecutable).real" ] && ok "launcher in place" || bad "launcher missing (run: claude-profiles update $n)"
    [ "$(plist_get "$app/Contents/Info.plist" CFBundleIdentifier)" = "$(meta_get "$pdir" bundle_id)" ] && ok "bundle id $(meta_get "$pdir" bundle_id)" || bad "bundle id changed"
    plist_get "$app/Contents/Info.plist" "CFBundleURLTypes" | grep -qw claude && bad "still registers claude:// (run: claude-profiles update $n)" || ok "does not claim claude://"
  done

  say "folder map"
  if [ -f "$MAP_FILE" ]; then
    local p a
    while IFS="$(printf '\t')" read -r p a; do
      case "$p" in ""|\#*) continue ;; esac
      [ -d "$p" ] || { bad "$p no longer exists"; continue; }
      [ "$a" = default ] || profile_exists "$a" || { bad "$p -> unknown profile '$a'"; continue; }
      ok "$p -> $a"
    done < "$MAP_FILE"
  else note "no mappings yet (claude-profiles map <folder> <profile>)"; fi

  say "link router"
  if [ -d "$(router_app)" ]; then router_status | sed 's/^/  /'; else note "not installed; sign-in links may reach the wrong window (claude-profiles router install)"; fi

  say "shell integration"
  if grep -qs "claude-profiles" "${ZDOTDIR:-$HOME}/.zshrc"; then ok "found in ~/.zshrc"; else note "not in ~/.zshrc (run ./install.sh)"; fi

  say ""
  if [ $PROBLEMS -eq 0 ]; then say "all good"; else say "$PROBLEMS problem(s) found"; return 1; fi
}
