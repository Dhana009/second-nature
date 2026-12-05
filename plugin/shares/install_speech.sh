#!/bin/bash
# Builds FluidAudio's command-line tool (fluidaudiocli) for the share inbox's
# voice notes. It uses FluidVoice's own model files in
# ~/Library/Application Support/FluidAudio/Models, so nothing large is
# downloaded when FluidVoice is installed. The folder is the speechToolsDir
# setting (default ~/.local/share/second-nature/fluidaudio).
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
TOOLS="$(python3 "$HERE/config.py" speechToolsDir)"
REPO="https://github.com/FluidInference/FluidAudio"

if [ ! -d "$TOOLS/.git" ]; then
  mkdir -p "$(dirname "$TOOLS")"
  git clone --depth 1 "$REPO" "$TOOLS"
fi
cd "$TOOLS"
swift build -c release --product fluidaudiocli
echo "built: $(python3 "$HERE/config.py" fluidaudio-cli)"
