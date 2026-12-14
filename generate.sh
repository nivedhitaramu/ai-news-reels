#!/usr/bin/env bash
# Rebuild a finished Reel from its config.
#   ./generate.sh configs/reel1_ai_news_motion.json     # no character (motion)
#   ./generate.sh configs/reel2_byte_character.json     # character (Byte)
#   ./generate.sh configs/reel3_tara_host.json          # human host, zero credits
set -euo pipefail
cfg="${1:?usage: ./generate.sh configs/<reel>.json}"
command -v ffmpeg >/dev/null || { echo "ffmpeg is required"; exit 1; }
if grep -q '"portrait"' "$cfg"; then
  if [ ! -s models/kokoro-v1.0.onnx ]; then
    mkdir -p models
    base=https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0
    curl -fL "$base/kokoro-v1.0.onnx" -o models/kokoro-v1.0.onnx
    curl -fL "$base/voices-v1.0.bin" -o models/voices-v1.0.bin
  fi
  python3 pipeline/assemble_host_reel.py "$cfg"
else
  python3 pipeline/assemble_reel.py "$cfg"
fi
