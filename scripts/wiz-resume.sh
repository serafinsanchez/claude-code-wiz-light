#!/bin/bash
# Runs after Claude's tool calls. If the light is blue because this session was
# waiting for you, you've answered, so show that Claude is working again.
DIR="$(dirname "$0")"
{ read -r STATE _ WAITING < "$DIR/.state"; } 2>/dev/null
[ "$STATE" = notify ] || exit 0

# Only look at the fields before the tool calls, which can be large.
INPUT="$(head -c 4096; cat >/dev/null)"
INPUT="${INPUT%%\"hook_event_name\"*}"

# A subagent can keep working while Claude waits for you.
case "$INPUT" in *'"agent_id"'*) exit 0 ;; esac

RE='"session_id": *"([^" ]+)"'
if [[ "$INPUT" =~ $RE ]] && [ "${BASH_REMATCH[1]}" = "$WAITING" ]; then
  "$DIR/wiz-on.sh"
fi
exit 0
