#!/bin/sh
# MASTER STUDIO V7.0 — reproducible install for Codex/Kimi/Claude hosts (idempotent).
# Arena: run with --arena to skip blocked items honestly. Never installs secrets.
set -e
ARENA=0; [ "$1" = "--arena" ] && ARENA=1
echo "== MASTER STUDIO V7.0 install (arena=$ARENA) =="
pip install --break-system-packages -r scripts/studio/requirements-studio.txt 2>/dev/null || pip install -r scripts/studio/requirements-studio.txt
echo "python media stack OK"
if [ "$ARENA" = "1" ]; then
  echo "SKIP RTK binary (Arena: release redirect blocked, no cargo) — see TOOL_STATUS.json"
  echo "SKIP Whisper models (Arena: huggingface.co unreachable) — code ready, NOT VERIFIED"
else
  echo "== RTK (official binary, github releases) =="
  curl -fsSL -o /tmp/rtk.tar.gz https://github.com/rtk-ai/rtk/releases/download/dev-1.3.0-rc.701/rtk-x86_64-unknown-linux-musl.tar.gz
  tar xzf /tmp/rtk.tar.gz -C /tmp && sudo install -m755 /tmp/rtk /usr/local/bin/rtk && rtk --version
  echo "== Whisper models (huggingface) =="
  python3 -c "from faster_whisper import WhisperModel; WhisperModel('tiny', device='cpu', compute_type='int8'); print('whisper tiny OK')"
fi
echo "== context-mode (npm) =="
npm install -g context-mode@2.2.4 && context-mode --version || npx -y context-mode@2.2.4 --version
echo "== graphify =="
graphify --help >/dev/null && echo "graphify CLI OK"
echo "== ffmpeg =="
python3 scripts/studio/media.py
echo "install done (see TOOL_STATUS.json for honest statuses)"
