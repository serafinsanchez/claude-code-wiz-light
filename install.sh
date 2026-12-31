#!/bin/bash
set -e

HOOK_DIR="$HOME/.claude/hooks/wiz"
SETTINGS="$HOME/.claude/settings.json"
SCRIPT_DIR="$(cd "$(dirname "$0")/scripts" && pwd)"

echo "=== WiZ Light for Claude Code ==="
echo ""

if ! command -v python3 >/dev/null; then
  echo "python3 is required. On macOS, install it with: xcode-select --install"
  exit 1
fi

# Start from the current configuration when reinstalling. Versions before the
# config file kept the IP in wiz-send.sh.
CURRENT_IP="$(unset WIZ_BULB_IP; . "$HOOK_DIR/wiz.conf" 2>/dev/null && echo "$WIZ_BULB_IP" || true)"
CURRENT_KEY="$(unset WIZ_SIGNING_KEY; . "$HOOK_DIR/wiz.conf" 2>/dev/null && echo "$WIZ_SIGNING_KEY" || true)"
if [ -z "$CURRENT_IP" ] && [ -f "$HOOK_DIR/wiz-send.sh" ]; then
  CURRENT_IP="$(sed -n 's/^WIZ_IP="\${WIZ_BULB_IP:-\([0-9.]*\)}"$/\1/p' "$HOOK_DIR/wiz-send.sh")"
fi

# 1. Prompt for bulb IP
read -r -p "Enter your WiZ bulb IP address${CURRENT_IP:+ [$CURRENT_IP]}: " BULB_IP
BULB_IP="${BULB_IP:-$CURRENT_IP}"
if ! python3 -c 'import ipaddress, sys; ipaddress.IPv4Address(sys.argv[1])' "$BULB_IP" 2>/dev/null; then
  echo "\"$BULB_IP\" is not an IP address. Find it in the WiZ app under Device info."
  exit 1
fi

# 2. Test the bulb, asking for a signing key only if it needs one
export WIZ_SIGNING_KEY="$CURRENT_KEY"
while true; do
  echo ""
  echo "Testing $BULB_IP (the bulb should turn on)..."
  RESULT=0
  python3 "$SCRIPT_DIR/wiz.py" test "$BULB_IP" || RESULT=$?
  case "$RESULT" in
    0) echo "Bulb found!"; break ;;
    4) echo "This bulb's firmware only accepts signed commands."
       echo "In the WiZ app, export your home for local integration and copy the"
       echo "udp_signing_key value from the exported JSON file." ;;
    5) echo "The bulb rejected the signing key. Check the key, and that this computer's clock is right." ;;
    *) if [ "$RESULT" = 3 ]; then
         echo "Warning: No response from $BULB_IP. Make sure:"
         echo "  - Your WiZ bulb is powered on"
         echo "  - You're on the same WiFi network"
         echo "  - The IP address is correct (check the WiZ app)"
         echo "  - \"Allow Local Communication\" is enabled in the WiZ app"
       else
         echo "Warning: The bulb answered but rejected the test command."
       fi
       read -r -p "Continue anyway? [y/N]: " CONTINUE
       if [ "$CONTINUE" != "y" ] && [ "$CONTINUE" != "Y" ]; then
         echo "Aborted."
         exit 1
       fi
       break ;;
  esac
  read -r -s -p "Signing key (32 characters, hidden): " WIZ_SIGNING_KEY
  echo ""
  if ! [[ "$WIZ_SIGNING_KEY" =~ ^[0-9a-fA-F]{32}$ ]]; then
    echo "That's not a 32-character hex key. Aborted."
    exit 1
  fi
done

# 3. Copy scripts, keeping a copy of any that were customized
echo ""
echo "Installing scripts to $HOOK_DIR..."
mkdir -p "$HOOK_DIR"
for SRC in "$SCRIPT_DIR"/*; do
  [ -f "$SRC" ] || continue
  DEST="$HOOK_DIR/$(basename "$SRC")"
  if [ -f "$DEST" ] && ! cmp -s "$SRC" "$DEST"; then
    cp "$DEST" "$DEST.bak"
    echo "  $(basename "$DEST") changed, previous version saved as $(basename "$DEST").bak"
  fi
  cp "$SRC" "$DEST"
done
chmod +x "$HOOK_DIR"/*.sh

# The key can control every light in the home, so keep this file private.
(umask 077 && cat > "$HOOK_DIR/wiz.conf.tmp" <<EOF
# Environment variables with the same names take precedence.
: "\${WIZ_BULB_IP:=$BULB_IP}"
: "\${WIZ_SIGNING_KEY:=$WIZ_SIGNING_KEY}"
EOF
)
mv "$HOOK_DIR/wiz.conf.tmp" "$HOOK_DIR/wiz.conf"

# 4. Configure hooks in settings.json
echo ""
echo "Configuring Claude Code hooks..."
python3 "$HOOK_DIR/wiz.py" hooks install "$SETTINGS" "$(claude --version 2>/dev/null || true)"

# 5. Quick test
echo ""
echo "Quick test: blue, then off..."
"$HOOK_DIR/wiz-notify.sh" </dev/null
sleep 2
"$HOOK_DIR/wiz-off.sh"

echo ""
echo "Installation complete! Your WiZ bulb will now respond to Claude Code events."
echo ""
echo "  Warm white = Claude is working"
echo "  Off        = Claude finished, was interrupted, or the session ended"
echo "  Blue       = Claude is waiting for you, until you answer"
echo "  Green      = Task completed (brief flash)"
echo ""
echo "To customize colors/brightness, edit the scripts in: $HOOK_DIR"
echo "To uninstall, run: ./uninstall.sh"
