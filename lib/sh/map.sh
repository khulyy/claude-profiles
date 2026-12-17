# shellcheck shell=bash
# SPDX-License-Identifier: MIT
# claude-profiles: folder to profile mapping
# Sourced by bin/claude-profiles; not meant to be run on its own.

# ---- folder map -------------------------------------------------------------
lookup_profile() { # <dir> -> profile name, or empty
  local dir="$1" best="" bestlen=0 p a
  [ -f "$MAP_FILE" ] || return 0
  while IFS="$(printf '\t')" read -r p a; do
    case "$p" in ""|\#*) continue ;; esac
    case "$dir" in
      "$p"|"$p"/*) [ ${#p} -gt $bestlen ] && { best="$a"; bestlen=${#p}; } ;;
    esac
  done < "$MAP_FILE"
  printf '%s' "$best"
}

# map_drop <field> <value>: remove every map line whose field (1 = folder, 2 = profile) equals value
map_drop() {
  [ -f "$MAP_FILE" ] || return 0
  local tmp; tmp="$(mktemp)"
  V="$2" awk -F'\t' -v f="$1" '$f != ENVIRON["V"]' "$MAP_FILE" > "$tmp" && mv "$tmp" "$MAP_FILE"
}

cmd_map() {
  [ $# -eq 2 ] || die "usage: claude-profiles map <folder> <name|default>"
  local dir; dir="$(resolve_dir "$1")" || die "folder not found: $1"
  [ "$2" = default ] || profile_exists "$2" || die "unknown profile: $2"
  mkdir -p "$HOME_DIR"
  [ -f "$MAP_FILE" ] || printf '# <folder>\t<profile>   (longest folder prefix wins)\n' > "$MAP_FILE"
  map_drop 1 "$dir"
  printf '%s\t%s\n' "$dir" "$2" >> "$MAP_FILE"
  say "mapped $dir -> $2"
}

cmd_unmap() {
  [ $# -eq 1 ] || die "usage: claude-profiles unmap <folder>"
  local dir; dir="$(resolve_dir "$1")" || die "folder not found: $1"
  map_drop 1 "$dir"
  say "unmapped $dir"
}

cmd_which() {
  local dir; dir="$(resolve_dir "${1:-$PWD}")" || die "folder not found: ${1:-}"
  local p; p="$(lookup_profile "$dir")"
  say "${p:-default}"
}
