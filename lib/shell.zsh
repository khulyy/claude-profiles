# SPDX-License-Identifier: MIT
# claude-profiles shell integration (zsh). Sourced from ~/.zshrc by install.sh.
#
#   claude            picks the profile from the current folder (see: claude-profiles map)
#   claude-<name>     runs Claude Code as that profile (one function per profile)
#   claude-as <name>  same, with the name as an argument
#
# Set CLAUDE_PROFILES_NO_WRAP=1 before sourcing to keep your own `claude` untouched.

_cp_root="${${(%):-%x}:A:h:h}"
(( $+commands[claude-profiles] )) || path=("$_cp_root/bin" $path)
unset _cp_root

claude-as() { command claude-profiles run "$@"; }

if [[ -z "${CLAUDE_PROFILES_NO_WRAP:-}" ]]; then
  claude() { command claude-profiles auto "$@"; }
fi

for _cp_dir in "${CLAUDE_PROFILES_HOME:-$HOME/.claude-profiles}"/profiles/*(N/); do
  [[ -f "$_cp_dir/meta" ]] || continue
  _cp_name="${_cp_dir:t}"
  eval "claude-${_cp_name}() { command claude-profiles run ${_cp_name} \"\$@\"; }"
done
unset _cp_dir _cp_name
