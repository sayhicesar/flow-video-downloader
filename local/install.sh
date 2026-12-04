#!/usr/bin/env bash
# Installs Flow Downloader on this Mac: http://localhost:8765, started automatically at login.
# Remove with:  bash install.sh --uninstall
set -euo pipefail

LABEL="com.flowdownloader.server"
APP="$HOME/Library/Application Support/FlowDownloader"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
SRC="$(cd "$(dirname "$0")" && pwd)"

launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true

if [ "${1:-}" = "--uninstall" ]; then
  rm -f "$PLIST"; rm -rf "$APP" "$HOME/Library/Caches/FlowDownloader"
  echo "Flow Downloader dihapus."; exit 0
fi

for t in yt-dlp ffmpeg deno; do command -v "$t" >/dev/null || brew install "$t"; done
PY="$(command -v python3)"

mkdir -p "$APP" "$HOME/Library/LaunchAgents"
cp "$SRC/server.py" "$SRC/index.html" "$APP/"

cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array><string>$PY</string><string>$APP/server.py</string></array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>StandardOutPath</key><string>$HOME/Library/Logs/FlowDownloader.log</string>
  <key>StandardErrorPath</key><string>$HOME/Library/Logs/FlowDownloader.log</string>
</dict>
</plist>
EOF

launchctl bootstrap "gui/$(id -u)" "$PLIST"
sleep 1
echo "Flow Downloader jalan di http://localhost:8765"
