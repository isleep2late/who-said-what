#!/usr/bin/env bash
# Linux/macOS version of the .bat files.
# Usage: ./transcribe.sh FILE [FILE ...]   (you can drag files into the terminal to paste their paths)
# Extra options pass straight through, e.g.:  ./transcribe.sh meeting.mp4 --speakers 3
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
VENV="$HERE/.transcriber-env"

if [ $# -eq 0 ]; then
  echo "Usage: $0 FILE [FILE ...] [--mode transcript|subtitles|patch|both|lyrics|srt|remove] [--speakers N] [--model small]"
  exit 1
fi

if [ ! -x "$VENV/bin/python" ]; then
  echo "First run: setting up, this downloads about 1 GB and takes a few minutes..."
  python3 -m venv "$VENV"
  "$VENV/bin/pip" install --upgrade pip
  "$VENV/bin/pip" install torch torchaudio faster-whisper speechbrain scikit-learn av imageio-ffmpeg \
    || { rm -rf "$VENV"; echo "Setup failed."; exit 1; }
fi

# Setups from before subtitles were added lack this one package.
"$VENV/bin/python" -c "import imageio_ffmpeg" 2>/dev/null || "$VENV/bin/pip" install imageio-ffmpeg

exec "$VENV/bin/python" "$HERE/app/transcribe.py" "$@"
