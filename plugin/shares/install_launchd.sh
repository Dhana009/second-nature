#!/bin/bash
# Writes the share inbox's two launchd jobs (collector every 5 minutes, prep
# every 30 minutes) and the daily memory sweep's (prepare every 30 minutes)
# with this Mac's paths. It does NOT load them. A job file already there is
# kept as it is (it may hold the person's own edits) and named as skipped;
# --force writes it again from its template.
#   bash install_launchd.sh [--force] [destination folder, default ~/Library/LaunchAgents]
# Then load each with: launchctl bootstrap "gui/$(id -u)" <the written file>
set -euo pipefail

FORCE=0
if [ "${1:-}" = "--force" ]; then
  FORCE=1
  shift
fi
HERE="$(cd "$(dirname "$0")" && pwd)"
PLUGIN="$(dirname "$HERE")"
DEST="${1:-$HOME/Library/LaunchAgents}"
# launchd's PATH has no Homebrew or ~/.local/bin: ffmpeg and claude live there.
JOB_PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
# The Python the jobs run: the plugin's own when it is installed (piece 15), else the Mac's /usr/bin/python3.
JOB_PYTHON=/usr/bin/python3
if [ -n "${CLAUDE_PLUGIN_DATA:-}" ] && [ -x "$CLAUDE_PLUGIN_DATA/venv/bin/python" ]; then
  JOB_PYTHON="$CLAUDE_PLUGIN_DATA/venv/bin/python"
fi

mkdir -p "$DEST"
for TEMPLATE in "$HERE"/launchd/*.plist; do
  TARGET="$DEST/$(basename "$TEMPLATE")"
  if [ -e "$TARGET" ] && [ "$FORCE" -ne 1 ]; then
    echo "skipped (already there, kept as it is; --force writes it again): $TARGET"
    continue
  fi
  sed -e "s#__PLUGIN_ROOT__#$PLUGIN#g" -e "s#__HOME__#$HOME#g" \
      -e "s#__PATH__#$JOB_PATH#g" -e "s#__PYTHON__#$JOB_PYTHON#g" "$TEMPLATE" > "$TARGET"
  plutil -lint "$TARGET" > /dev/null
  echo "written (not loaded): $TARGET"
done
