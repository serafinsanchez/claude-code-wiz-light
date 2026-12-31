#!/bin/bash
# Usage: wiz-send.sh '<json command>' [state name] [session id]
#
# Sends one command to the bulb without waiting for a reply, so hooks never
# slow Claude down. It must stay silent and exit 0: Claude Code can feed a
# hook's stdout to Claude, and exit code 2 would block the prompt or response.
DIR="$(cd "$(dirname "$0")" && pwd)"
[ -f "$DIR/wiz.conf" ] && . "$DIR/wiz.conf"

if [ -z "$WIZ_BULB_IP" ]; then
  exit 0
fi

# Lets wiz-complete.sh and wiz-resume.sh tell what the light is showing, and
# whether another event has changed it.
[ -n "$2" ] && echo "$2 $$-$RANDOM $3" > "$DIR/.state"

MSG="$1"
if [ -n "$WIZ_SIGNING_KEY" ]; then
  # Newer firmware only accepts commands signed with the home's key.
  MSG="$(WIZ_SIGNING_KEY="$WIZ_SIGNING_KEY" python3 "$DIR/wiz.py" sign "$1" 2>/dev/null)"
fi

# UDP can drop packets, so send twice. Repeating a command is harmless.
for _ in 1 2; do
  printf '%s' "$MSG" > "/dev/udp/$WIZ_BULB_IP/38899"
done 2>/dev/null
exit 0
