#!/bin/bash
# Isolated CPU vision engine: never rebuild or stop the existing text llama.cpp.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="$ROOT/venv/bin/python"
BASE="$(dirname "$ROOT")/vision_director"
SRC="$BASE/llama.cpp"
MODELS="$BASE/models"
mkdir -p "$BASE" "$MODELS"

# Install only when no OpenCV variant is present; never uninstall an existing dependency.
if ! "$PY" -c 'import cv2' >/dev/null 2>&1; then
  "$PY" -m pip install --only-binary=:all: opencv-contrib-python-headless==4.11.0.86
fi
PYTHONPATH="$ROOT/server" "$PY" -c 'from mobile_video_vision_v1 import cv_module; print("CSRT:",cv_module().__version__)'

command -v cmake >/dev/null || { echo "cmake is required"; exit 1; }
if [ ! -d "$SRC/.git" ]; then
  git clone --depth 1 --branch b12757 https://github.com/ggml-org/llama.cpp.git "$SRC"
fi
git -C "$SRC" rev-parse HEAD
cmake -S "$SRC" -B "$SRC/build-cpu" -DCMAKE_BUILD_TYPE=Release \
  -DGGML_NATIVE=OFF -DGGML_METAL=OFF -DGGML_AVX=OFF -DGGML_AVX2=OFF \
  -DGGML_AVX512=OFF -DGGML_AVX_VNNI=OFF -DGGML_FMA=OFF -DGGML_F16C=OFF \
  -DGGML_BMI2=OFF -DGGML_CPU_ALL_VARIANTS=OFF -DGGML_OPENMP=OFF \
  -DGGML_CPU_REPACK=OFF -DGGML_LLAMAFILE=OFF -DLLAMA_BUILD_TESTS=OFF \
  -DLLAMA_BUILD_SERVER=ON
cmake --build "$SRC/build-cpu" --target llama-server -j 4
BIN="$SRC/build-cpu/bin/llama-server"
"$BIN" --version
MODEL="Qwen2.5-VL-3B-Instruct-Q4_K_M.gguf"
MMPROJ="mmproj-Qwen2.5-VL-3B-Instruct-Q8_0.gguf"
REPO="https://huggingface.co/ggml-org/Qwen2.5-VL-3B-Instruct-GGUF/resolve/main"
for name in "$MODEL" "$MMPROJ"; do
  if [ ! -f "$MODELS/$name" ]; then
    curl --fail --location --retry 3 -C - "$REPO/$name" -o "$MODELS/$name.part"
    mv "$MODELS/$name.part" "$MODELS/$name"
  fi
  [ "$(head -c 4 "$MODELS/$name")" = GGUF ] || { echo "Invalid GGUF: $name"; exit 1; }
done

# Register only this dedicated service (8089, loopback, CPU, low priority).
"$PY" "$ROOT/server/install_mobile_vision_v1.py" --binary "$BIN" \
  --model "$MODELS/$MODEL" --mmproj "$MODELS/$MMPROJ"
