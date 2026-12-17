#!/bin/bash
# SPDX-License-Identifier: MIT
# Installs the claude-profiles command and the zsh integration.
#   ./install.sh              install
#   ./install.sh --uninstall  remove the command and the ~/.zshrc block
# Your profiles, data and Claude apps are never touched by this script.
set -eu

ROOT="$(cd -P "$(dirname "$0")" && pwd)"
PREFIX="${PREFIX:-$HOME/.local}"
ZSHRC="${ZSHRC:-${ZDOTDIR:-$HOME}/.zshrc}"
BEGIN="# >>> claude-profiles >>>"
END="# <<< claude-profiles <<<"

strip_block() {
  [ -f "$ZSHRC" ] || return 0
  local tmp; tmp="$(mktemp)"
  awk -v b="$BEGIN" -v e="$END" '$0==b{skip=1} !skip{print} $0==e{skip=0}' "$ZSHRC" > "$tmp"
  cat "$tmp" > "$ZSHRC"; rm -f "$tmp"
}

if [ "${1:-}" = "--uninstall" ]; then
  rm -f "$PREFIX/bin/claude-profiles"
  strip_block
  echo "removed $PREFIX/bin/claude-profiles and the block in $ZSHRC"
  echo "profiles in ~/.claude-profiles and their apps are untouched (use: claude-profiles remove <name>)"
  exit 0
fi

[ "$(uname)" = Darwin ] || { echo "claude-profiles is macOS-only for now" >&2; exit 1; }

mkdir -p "$PREFIX/bin"
ln -sf "$ROOT/bin/claude-profiles" "$PREFIX/bin/claude-profiles"

touch "$ZSHRC"
strip_block
{
  echo "$BEGIN"
  case ":$PATH:" in *":$PREFIX/bin:"*) ;; *) echo "export PATH=\"$PREFIX/bin:\$PATH\"" ;; esac
  echo "source \"$ROOT/lib/shell.zsh\""
  echo "$END"
} >> "$ZSHRC"

echo "installed: $PREFIX/bin/claude-profiles -> $ROOT/bin/claude-profiles"
echo "updated:   $ZSHRC"
echo
echo "Open a new terminal, then:"
echo "  claude-profiles add work --color blue"
echo "  claude-profiles doctor"
