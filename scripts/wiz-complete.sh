#!/bin/bash
DIR="$(dirname "$0")"
BEFORE="$(cat "$DIR/.state" 2>/dev/null)"
"$DIR/wiz-send.sh" '{"id":1,"method":"setPilot","params":{"state":true,"r":0,"g":255,"b":0,"dimming":100}}'
sleep 1.5

# Go back to how the light was, unless another event changed it during the flash.
if [ "$(cat "$DIR/.state" 2>/dev/null)" = "$BEFORE" ]; then
  case "${BEFORE%% *}" in
    off) "$DIR/wiz-off.sh" ;;
    notify) "$DIR/wiz-notify.sh" "${BEFORE##* }" ;;
    *) "$DIR/wiz-on.sh" ;;
  esac
fi
exit 0
