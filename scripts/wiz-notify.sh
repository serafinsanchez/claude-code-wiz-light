#!/bin/bash
# Usage: wiz-notify.sh [session id]   (hooks pass the session in JSON on stdin)
if [ $# -gt 0 ]; then
  SESSION="$1"
elif [ ! -t 0 ]; then
  RE='"session_id": *"([^" ]*)"'
  [[ "$(cat)" =~ $RE ]] && SESSION="${BASH_REMATCH[1]}"
fi
"$(dirname "$0")/wiz-send.sh" '{"id":1,"method":"setPilot","params":{"state":true,"r":0,"g":100,"b":255,"dimming":100}}' notify "$SESSION"
