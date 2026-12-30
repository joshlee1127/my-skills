#!/usr/bin/env bash
# setup.sh [qwen]：安裝語音工具和模型。下載一次，之後重複使用。
set -euo pipefail
home="${VOICEOVER_HOME:-$HOME/.cache/video-voiceover}"
mkdir -p "$home/models"
for t in ffmpeg ffprobe node uv curl tar; do command -v "$t" >/dev/null || { echo "缺少 $t"; exit 1; }; done
py() { [ -x "$1/Scripts/python.exe" ] && echo "$1/Scripts/python.exe" || echo "$1/bin/python"; }
[ -d "$home/venv" ] || uv venv -q --python 3.12 "$home/venv"
uv pip install -q --python "$(py "$home/venv")" edge-tts sherpa-onnx soundfile numpy
asr=sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17
if [ ! -f "$home/models/$asr/tokens.txt" ]; then
  curl -fL --retry 3 -o "$home/models/asr.tar.bz2" "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/$asr.tar.bz2"
  tar xjf "$home/models/asr.tar.bz2" -C "$home/models"
fi
if [ "${1:-}" = qwen ]; then
  [ -d "$home/venv-qwen" ] || uv venv -q --python 3.12 "$home/venv-qwen"
  uv pip install -q --python "$(py "$home/venv-qwen")" qwen-tts
  "$(py "$home/venv-qwen")" -c "import sys; from huggingface_hub import snapshot_download as d; d('Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice', local_dir=sys.argv[1])" "$home/models/qwen"
fi
echo "PY=$(py "$home/venv")"
