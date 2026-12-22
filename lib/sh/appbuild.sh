# shellcheck shell=bash
# SPDX-License-Identifier: MIT
# claude-profiles: building a profile app: icon tint, patching, cloning
# Sourced by bin/claude-profiles; not meant to be run on its own.

# ---- icon tinting -----------------------------------------------------------
color_to_rotation() {
  case "$1" in
    red) echo 340 ;;   yellow) echo 40 ;;   green) echo 110 ;;
    teal) echo 155 ;;  blue) echo 195 ;;    purple) echo 250 ;;
    pink) echo 310 ;;  gray|grey) echo gray ;;
    ''|*[!0-9-]*) return 1 ;;
    *) echo "$1" ;;
  esac
}

tint_icon() { # <src.icns> <dst.icns> <color>
  local rot tool tmp
  rot="$(color_to_rotation "$3")" || { warn "unknown color '$3' (skipping icon)"; return 1; }
  command -v swiftc >/dev/null 2>&1 || { warn "swiftc not found; keeping the original icon"; return 1; }
  tmp="$(mktemp -d)"
  tool="$tmp/tint-icon"
  if ! swiftc -O -o "$tool" "$ROOT/lib/tint-icon.swift" >/dev/null 2>&1; then
    rm -rf "$tmp"; warn "could not build the icon tool; keeping the original icon"; return 1
  fi
  "$tool" "$1" "$2" "$rot" >/dev/null 2>&1
  local rc=$?
  rm -rf "$tmp"
  [ $rc -eq 0 ] || { warn "icon tinting failed; keeping the original icon"; return 1; }
}

# ---- build / patch a profile app -------------------------------------------
# Turns a fresh copy of Claude.app into a profile app:
#   * the real executable becomes <exe>.real, a tiny launcher takes its place
#   * its own bundle id and display name
#   * no claude:// scheme (the link router owns it)
#   * optional tinted icon, then an ad-hoc re-sign
patch_app() { # app bundle_id title data_dir config_dir color
  local app="$1" bundle_id="$2" title="$3" data_dir="$4" config_dir="$5" color="$6"
  local plist="$app/Contents/Info.plist" macos="$app/Contents/MacOS" exe i s icon

  exe="$(plist_get "$plist" CFBundleExecutable)"; [ -n "$exe" ] || exe="Claude"
  [ -f "$macos/$exe" ] || die "unexpected app layout: $macos/$exe is missing"
  mv "$macos/$exe" "$macos/$exe.real"
  {
    printf '#!/bin/bash\n'
    printf 'DIR="$(cd "$(dirname "$0")" && pwd)"\n'
    printf 'export CLAUDE_CONFIG_DIR=%q\n' "$config_dir"
    printf 'unset ANTHROPIC_API_KEY\n'
    printf 'exec "$DIR/%s.real" --user-data-dir=%q "$@"\n' "$exe" "$data_dir"
  } > "$macos/$exe"
  chmod +x "$macos/$exe"

  plist_set "$plist" CFBundleIdentifier "$bundle_id"
  plist_set "$plist" CFBundleDisplayName "Claude $title"

  i=0
  while s="$(plist_get "$plist" "CFBundleURLTypes:$i:CFBundleURLSchemes:0")"; do
    if [ "$s" = "claude" ]; then
      /usr/libexec/PlistBuddy -c "Delete :CFBundleURLTypes:$i" "$plist" >/dev/null
      break
    fi
    i=$((i + 1))
  done

  if [ -n "$color" ]; then
    icon="$(plist_get "$plist" CFBundleIconFile)"
    case "$icon" in ""|*.icns) ;; *) icon="$icon.icns" ;; esac
    if [ -n "$icon" ] && [ -f "$app/Contents/Resources/$icon" ]; then
      if tint_icon "$app/Contents/Resources/$icon" "$app/Contents/Resources/tinted-new.icns" "$color"; then
        mv "$app/Contents/Resources/tinted-new.icns" "$app/Contents/Resources/$icon"
        # Newer Claude builds also name an icon in Assets.car (CFBundleIconName),
        # and macOS prefers it over the .icns. Drop the key so the tinted file is used.
        /usr/libexec/PlistBuddy -c "Delete :CFBundleIconName" "$plist" >/dev/null 2>&1
      fi
      rm -f "$app/Contents/Resources/tinted-new.icns"
    fi
  fi

  xattr -dr com.apple.quarantine "$app" 2>/dev/null
  codesign --force --deep --sign - "$app" >/dev/null 2>&1 ||
    die "ad-hoc code signing failed for $app"

  # Make macOS drop its cached icon for this path (a rebuilt app keeps the path).
  touch "$app"
  local lsreg=/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister
  [ ! -x "$lsreg" ] || "$lsreg" -f "$app" >/dev/null 2>&1 || true
}

clone_app() { # src dst  (APFS clone when possible: instant and nearly free)
  rm -rf "$2"
  cp -Rc "$1" "$2" 2>/dev/null && return 0
  rm -rf "$2"
  cp -R "$1" "$2"
}
