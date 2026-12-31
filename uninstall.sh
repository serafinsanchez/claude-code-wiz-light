#!/bin/bash
set -e

HOOK_DIR="$HOME/.claude/hooks/wiz"
SETTINGS="$HOME/.claude/settings.json"
SCRIPT_DIR="$(cd "$(dirname "$0")/scripts" && pwd)"

echo "=== Uninstall WiZ Light for Claude Code ==="
echo ""

# 1. Remove hooks from settings.json
echo "Removing hooks from settings.json..."
python3 "$SCRIPT_DIR/wiz.py" hooks remove "$SETTINGS"

# 2. Remove scripts
if [ -d "$HOOK_DIR" ]; then
  echo "Removing scripts from $HOOK_DIR..."
  rm -rf "$HOOK_DIR"
fi

echo ""
echo "Uninstalled. Your WiZ bulb will no longer respond to Claude Code events."
