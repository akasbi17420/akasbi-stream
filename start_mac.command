#!/bin/bash
# Akasbi Stream — macOS / Linux launcher  ·  (c) Mouhssine Akasbi · MIT
cd "$(dirname "$0")"
if lsof -iTCP:8765 -sTCP:LISTEN >/dev/null 2>&1; then echo "Akasbi Stream is already running"; exit 0; fi
if [ ! -d .venv ]; then python3 -m venv .venv; fi
if ! cmp -s requirements.txt .venv/req.txt; then .venv/bin/pip install -q -r requirements.txt && cp requirements.txt .venv/req.txt; fi
if ! command -v ffmpeg >/dev/null 2>&1 && [ ! -x ffmpeg/ffmpeg ]; then
  echo "FFmpeg not found — install it with:  brew install ffmpeg   (or put the binary in ./ffmpeg/)"
fi
echo "Akasbi Stream: http://127.0.0.1:8765"
exec .venv/bin/python app.py "$@"
