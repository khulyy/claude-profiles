# shellcheck shell=bash
# SPDX-License-Identifier: MIT
# claude-profiles: the claude:// link router
# Sourced by bin/claude-profiles; not meant to be run on its own.

# ---- link router ------------------------------------------------------------
router_app()   { printf '%s/%s.app' "$APPS_DIR" "$ROUTER_NAME"; }
router_agent() { printf '%s/Library/LaunchAgents/%s.plist' "$HOME" "$ROUTER_ID"; }

router_install() {
  command -v swiftc >/dev/null 2>&1 || die "swiftc not found. Install the Xcode Command Line Tools: xcode-select --install"
  local app; app="$(router_app)"
  say "Building the link router ..."
  rm -rf "$app"; mkdir -p "$app/Contents/MacOS"
  swiftc -O -o "$app/Contents/MacOS/router" "$ROOT/lib/router/main.swift" -framework AppKit ||
    die "build failed"
  cat > "$app/Contents/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleExecutable</key><string>router</string>
<key>CFBundleIdentifier</key><string>$ROUTER_ID</string>
<key>CFBundleName</key><string>$ROUTER_NAME</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleVersion</key><string>1</string>
<key>LSUIElement</key><true/>
<key>CFBundleURLTypes</key><array><dict>
  <key>CFBundleURLName</key><string>claude</string>
  <key>CFBundleURLSchemes</key><array><string>claude</string></array>
</dict></array>
</dict></plist>
EOF
  codesign --force --sign - "$app" >/dev/null 2>&1 || die "signing the router failed"
  [ -x "$LSREGISTER" ] && "$LSREGISTER" -f "$app" >/dev/null 2>&1
  say "  built $app"

  [ -z "${CLAUDE_PROFILES_NO_LAUNCHD:-}" ] || { say "  (launch agent skipped)"; return 0; }
  local agent; agent="$(router_agent)"
  mkdir -p "$(dirname "$agent")" "$HOME_DIR"
  cat > "$agent" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>$ROUTER_ID</string>
<key>ProgramArguments</key><array><string>$app/Contents/MacOS/router</string></array>
<key>RunAtLoad</key><true/>
<key>KeepAlive</key><true/>
<key>ThrottleInterval</key><integer>10</integer>
</dict></plist>
EOF
  launchctl bootout "gui/$(id -u)/$ROUTER_ID" >/dev/null 2>&1
  launchctl bootstrap "gui/$(id -u)" "$agent" || die "could not start the launch agent"
  say "  started (log: $HOME_DIR/router.log)"
}

router_uninstall() {
  launchctl bootout "gui/$(id -u)/$ROUTER_ID" >/dev/null 2>&1
  rm -f "$(router_agent)"
  [ -d "$(router_app)" ] && rm -rf "$(router_app)"
  say "router removed. claude:// links fall back to whichever Claude app registered last."
}

router_status() {
  local app; app="$(router_app)"
  if [ ! -d "$app" ]; then say "router: not installed (claude-profiles router install)"; return 1; fi
  if pgrep -f -- "$app/Contents/MacOS/router" >/dev/null 2>&1; then say "router: running"
  else say "router: installed but not running"; fi
  say "claude:// handler: $("$app/Contents/MacOS/router" --print-handler 2>/dev/null)"
}

cmd_router() {
  case "${1:-status}" in
    install) router_install ;;
    uninstall) router_uninstall ;;
    status) router_status ;;
    *) die "usage: claude-profiles router <install|uninstall|status>" ;;
  esac
}
