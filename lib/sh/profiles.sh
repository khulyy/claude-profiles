# shellcheck shell=bash
# SPDX-License-Identifier: MIT
# claude-profiles: profile lifecycle: add, update, list, open, remove
# Sourced by bin/claude-profiles; not meant to be run on its own.

# ---- adopting existing folders (add --data-dir / --config-dir) ---------------
adopt_path() { # <path> <option> -> absolute path, or an error
  local p="$1" opt="$2"
  # shellcheck disable=SC2088  # matching a literal "~" on purpose; we expand it ourselves
  case "$p" in
    "~"|"~/"*) p="$HOME${p#\~}" ;;
  esac
  case "$p" in
    /*) ;;
    *) die "$opt needs an absolute path (got '$1')" ;;
  esac
  case "$p" in
    *'
'*|*=*) die "$opt: the path can't contain a newline or '='" ;;
  esac
  while [ "${#p}" -gt 1 ] && [ "${p%/}" != "$p" ]; do p="${p%/}"; done
  printf '%s' "$p"
}

used_by_other() { # <meta key> <value> -> prints the profile that already uses it
  local n
  for n in $(list_profiles); do
    if [ "$(meta_get "$(profile_dir "$n")" "$1")" = "$2" ] ||
       { [ "$1" = config_dir ] && [ -z "$(meta_get "$(profile_dir "$n")" config_dir)" ] &&
         [ "$(profile_dir "$n")/config" = "$2" ]; }; then
      printf '%s' "$n"; return 0
    fi
  done
  return 1
}

adopted_data_check() { # <data dir>
  local who
  [ "$1" != "$DATA_ROOT/Claude" ] || die "--data-dir is the data folder of the default Claude; use 'default' for that"
  if who="$(used_by_other data_dir "$1")"; then die "--data-dir is already used by profile '$who'"; fi
  [ ! -e "$1" ] || [ -d "$1" ] || die "--data-dir exists and is not a folder: $1"
  [ ! -d "$1" ] || say "Adopting the existing data folder: $1"
}

adopted_config_check() { # <config dir>
  local who
  if who="$(used_by_other config_dir "$1")"; then die "--config-dir is already used by profile '$who'"; fi
  [ ! -e "$1" ] || [ -d "$1" ] || die "--config-dir exists and is not a folder: $1"
  [ ! -d "$1" ] || say "Adopting the existing Claude Code folder: $1"
}

# ---- add --------------------------------------------------------------------
cmd_add() {
  local name="" title="" color="" data_opt="" config_opt=""
  while [ $# -gt 0 ]; do
    case "$1" in
      --data-dir) [ $# -ge 2 ] || die "--data-dir needs a value"; data_opt="$2"; shift 2 ;;
      --config-dir) [ $# -ge 2 ] || die "--config-dir needs a value"; config_opt="$2"; shift 2 ;;
      --title) [ $# -ge 2 ] || die "--title needs a value"; title="$2"; shift 2 ;;
      --color) [ $# -ge 2 ] || die "--color needs a value"; color="$2"; shift 2 ;;
      -h|--help) add_usage; return 0 ;;
      -*) die "unknown option: $1" ;;
      *) [ -z "$name" ] || die "unexpected argument: $1"; name="$1"; shift ;;
    esac
  done
  [ -n "$name" ] || { add_usage >&2; exit 2; }
  valid_name "$name" || die "invalid name '$name' (use lowercase letters, digits and dashes; 'default' is reserved)"
  [ -n "$title" ] || title="$(title_from_name "$name")"
  case "$title" in */*|*:*) die "the title can't contain / or :" ;; esac
  [ -z "$color" ] || color_to_rotation "$color" >/dev/null || die "unknown color '$color' (red yellow green teal blue purple pink gray, or degrees)"
  need_source_app
  profile_exists "$name" && die "profile '$name' already exists"

  local app="$APPS_DIR/Claude $title.app"
  [ -e "$app" ] && die "$app already exists"
  local base_id; base_id="$(plist_get "$SOURCE_APP/Contents/Info.plist" CFBundleIdentifier)"
  [ -n "$base_id" ] || die "can't read the bundle id of $SOURCE_APP"
  local bundle_id="$base_id.$name"
  local pdir; pdir="$(profile_dir "$name")"
  local config_dir="$pdir/config"
  local data_dir="$DATA_ROOT/Claude-$name"
  local adopted_cfg=0
  if [ -n "$data_opt" ]; then data_dir="$(adopt_path "$data_opt" "--data-dir")" || exit 1; adopted_data_check "$data_dir" || exit 1; fi
  if [ -n "$config_opt" ]; then config_dir="$(adopt_path "$config_opt" "--config-dir")" || exit 1; adopted_cfg=1; adopted_config_check "$config_dir" || exit 1; fi

  say "Creating profile '$name' ..."
  mkdir -p "$APPS_DIR" "$pdir"
  [ -d "$config_dir" ] || mkdir -p "$config_dir"
  clone_app "$SOURCE_APP" "$app" || { rm -rf "$app"; die "could not copy $SOURCE_APP"; }
  ( patch_app "$app" "$bundle_id" "$title" "$data_dir" "$config_dir" "$color" ) || {
    rm -rf "$app"; [ $adopted_cfg -eq 1 ] || rmdir "$config_dir" 2>/dev/null; rmdir "$pdir" 2>/dev/null; exit 1; }

  {
    printf 'title=%s\n' "$title"
    printf 'color=%s\n' "$color"
    printf 'app=%s\n' "$app"
    printf 'bundle_id=%s\n' "$bundle_id"
    printf 'data_dir=%s\n' "$data_dir"
    printf 'config_dir=%s\n' "$config_dir"
    printf 'source_version=%s\n' "$(app_version "$SOURCE_APP")"
  } > "$pdir/meta"

  say "  app:      $app"
  say "  data:     $data_dir"
  say "  CLI home: $config_dir"
  say ""
  say "Open it with:  claude-profiles open $name"
  say "Sign in once inside that window; it keeps its own login from now on."
}

add_usage() {
  cat <<'EOF'
usage: claude-profiles add <name> [--title "Display Name"] [--color <color>]
                           [--data-dir <folder>] [--config-dir <folder>]

  <name>     lowercase letters, digits, dashes (e.g. work, client-a)
  --title    shown in the Dock and the app name (default: derived from <name>)
  --color    tint the icon so you can tell windows apart:
             red yellow green teal blue purple pink gray, or hue degrees
  --data-dir    use an existing Claude Desktop data folder instead of creating
                "Claude-<name>" (to adopt a setup you already have; absolute path)
  --config-dir  use an existing Claude Code folder (CLAUDE_CONFIG_DIR) instead of
                ~/.claude-profiles/profiles/<name>/config
EOF
}

# ---- update -----------------------------------------------------------------
update_one() {
  local name="$1" pdir app title color bundle_id data_dir
  pdir="$(profile_dir "$name")"
  app="$(meta_get "$pdir" app)"; title="$(meta_get "$pdir" title)"
  color="$(meta_get "$pdir" color)"; bundle_id="$(meta_get "$pdir" bundle_id)"
  data_dir="$(meta_get "$pdir" data_dir)"
  is_running "$app" && { warn "'$name' is running; quit it first (skipped)"; return 1; }
  say "Updating '$name' ..."
  clone_app "$SOURCE_APP" "$app" || die "could not copy $SOURCE_APP"
  ( patch_app "$app" "$bundle_id" "$title" "$data_dir" "$(profile_config "$pdir")" "$color" ) ||
    die "patching failed for '$name'"
  meta_set "$pdir" source_version "$(app_version "$SOURCE_APP")"
  say "  now at $(app_version "$app")"
}

cmd_update() {
  local targets="" n color="" set_color=0
  while [ $# -gt 0 ]; do
    case "$1" in
      --all) shift ;;
      --color) [ $# -ge 2 ] || die "--color needs a value"; color="$2"; set_color=1; shift 2 ;;
      -h|--help) update_usage; return 0 ;;
      -*) die "unknown option: $1" ;;
      *) profile_exists "$1" || die "unknown profile: $1"; targets="$targets$1
"; shift ;;
    esac
  done
  need_source_app
  if [ $set_color -eq 1 ]; then
    # shellcheck disable=SC2086
    set -- $targets
    [ $# -eq 1 ] || die "--color needs exactly one profile name"
    [ "$color" != none ] || color=""
    [ -z "$color" ] || color_to_rotation "$color" >/dev/null || die "unknown color '$color' (red yellow green teal blue purple pink gray, degrees, or none)"
    is_running "$(meta_get "$(profile_dir "$1")" app)" && die "'$1' is running; quit it first"
    meta_set "$(profile_dir "$1")" color "$color"
  fi
  [ -n "$targets" ] || targets="$(list_profiles)"
  [ -n "$targets" ] || { say "no profiles to update"; return 0; }
  for n in $targets; do update_one "$n"; done
}

update_usage() {
  cat <<'EOF2'
usage: claude-profiles update [name ...|--all]
       claude-profiles update <name> --color <color>

Rebuilds profile apps from the installed Claude.app. Login, data and the icon
color are kept. Quit the profile's window first.

  --color    change one profile's icon color while rebuilding it:
             red yellow green teal blue purple pink gray, hue degrees,
             or 'none' for the original icon
EOF2
}

# ---- list / open / remove ---------------------------------------------------
cmd_list() {
  local src_v; src_v="$(app_version "$SOURCE_APP")"
  printf '%-16s %-10s %-9s %s\n' PROFILE VERSION STATE APP
  printf '%-16s %-10s %-9s %s\n' default "${src_v:--}" "-" "$SOURCE_APP"
  local n pdir app v state flag
  for n in $(list_profiles); do
    pdir="$(profile_dir "$n")"; app="$(meta_get "$pdir" app)"
    v="$(app_version "$app")"; [ -n "$v" ] || v="missing"
    flag=""; [ -n "$src_v" ] && [ "$v" != "$src_v" ] && flag=" (outdated)"
    state="closed"; is_running "$app" && state="running"
    printf '%-16s %-10s %-9s %s\n' "$n" "$v$flag" "$state" "$app"
  done
}

cmd_open() {
  local name="${1:-}"; [ -n "$name" ] || die "usage: claude-profiles open <name|default>"
  if [ "$name" = default ]; then open -a "$SOURCE_APP"; return; fi
  profile_exists "$name" || die "unknown profile: $name"
  open -n "$(meta_get "$(profile_dir "$name")" app)"
}

to_trash() { # <path> <label> — never deletes, only moves to ~/.Trash
  [ -e "$1" ] || return 0
  mkdir -p "$HOME/.Trash"
  mv "$1" "$HOME/.Trash/$2 $(date +%Y%m%d-%H%M%S)"
}

cmd_remove() {
  local name="" purge=0 yes=0
  while [ $# -gt 0 ]; do
    case "$1" in
      --purge) purge=1; shift ;;
      --yes) yes=1; shift ;;
      -*) die "unknown option: $1" ;;
      *) name="$1"; shift ;;
    esac
  done
  [ -n "$name" ] || die "usage: claude-profiles remove <name> [--purge [--yes]]"
  profile_exists "$name" || die "unknown profile: $name"
  local pdir app data_dir config_dir; pdir="$(profile_dir "$name")"
  app="$(meta_get "$pdir" app)"; data_dir="$(meta_get "$pdir" data_dir)"; config_dir="$(profile_config "$pdir")"
  is_running "$app" && die "'$name' is running; quit it first"

  # Folders the profile adopted existed before it (or live outside our own places). Trashing them is
  # what --purge does, so ask for a typed confirmation first, before anything is deleted.
  if [ $purge -eq 1 ]; then
    local adopted=""
    [ "$data_dir" = "$DATA_ROOT/Claude-$name" ] || adopted="$adopted
  $data_dir"
    [ "$config_dir" = "$pdir/config" ] || adopted="$adopted
  $config_dir"
    if [ -n "$adopted" ]; then
      say "These folders were adopted from an existing setup, and --purge will move them to the Trash:$adopted"
      confirm_name "$name" "$yes" || die "cancelled; nothing was changed"
    fi
  fi

  # The app is a regenerable copy and only deleted if it still looks like one of ours.
  if [ -d "$app" ] && [ -f "$app/Contents/MacOS/$(plist_get "$app/Contents/Info.plist" CFBundleExecutable).real" ]; then
    rm -rf "$app"; say "removed $app"
  elif [ -e "$app" ]; then
    warn "$app doesn't look like a profile app; left in place"
  fi

  if [ $purge -eq 1 ]; then
    to_trash "$data_dir" "claude-profiles-$name-data"; to_trash "$config_dir" "claude-profiles-$name-cli-home"
    say "moved to the Trash (if they existed): $data_dir and $config_dir"
    rm -rf "$pdir"
  else
    say "kept your data: $data_dir and $config_dir"
    say "(re-add the same name later to get it back, or use --purge to trash it)"
    rm -f "$pdir/meta"
  fi
  map_drop 2 "$name"
}
