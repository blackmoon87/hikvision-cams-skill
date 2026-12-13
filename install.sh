#!/usr/bin/env bash
set -euo pipefail

SKILL_DIR="$(cd "$(dirname "$0")" && pwd)"
GLOBAL_SKILL_TARGET="$HOME/.gemini/config/skills/hikvision-cams"
BIN_TARGET="$HOME/.local/bin/hikvision-cams"

mkdir -p "$HOME/.gemini/config/skills" "$HOME/.local/bin"
chmod +x "$SKILL_DIR/scripts/hikvision_cams.py" "$SKILL_DIR/scripts/live_server.py"

rm -rf "$GLOBAL_SKILL_TARGET"
cp -R "$SKILL_DIR" "$GLOBAL_SKILL_TARGET"
ln -sf "$GLOBAL_SKILL_TARGET/scripts/hikvision_cams.py" "$BIN_TARGET"
ln -sf "$GLOBAL_SKILL_TARGET/scripts/live_server.py" "$HOME/.local/bin/hikvision-cams-server"

echo "✅ Installed skill to: $GLOBAL_SKILL_TARGET"
echo "✅ Linked CLI command: $BIN_TARGET"
echo "👉 Next step: copy .env.example to .env and set HIK_USER / HIK_PASS (chmod 600 .env)"
