#!/bin/bash
# Install only the local rendering engine; do not touch the text/vision/ASR engines.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="$ROOT/venv/bin/python"
DIR="$ROOT/server/mobile_remotion"
command -v node >/dev/null || { echo "Node.js is required"; exit 1; }
command -v npm >/dev/null || { echo "npm is required"; exit 1; }
command -v ffmpeg >/dev/null || { echo "ffmpeg is required for the real render test"; exit 1; }
command -v ffprobe >/dev/null || { echo "ffprobe is required for the real render test"; exit 1; }
node --version
npm --version
mkdir -p "$DIR/.remotion"
rm -f "$DIR/.remotion/verified.json"
npm --prefix "$DIR" install --no-audit --no-fund
node --check "$DIR/render.mjs"
node --check "$DIR/validate-generated.mjs"
node --test "$DIR/validate-generated.test.mjs"
# Execute the actual renderer on synthetic video + sound; never mark ready
# based only on package installation or a mocked test.
cd "$ROOT"
"$PY" -m pytest -q -s tests/test_mobile_video_editorial_v1.py::test_real_mp4_preview_and_export_with_graphics
"$PY" - <<'PYTEST'
import json
from pathlib import Path
p=Path("server/mobile_remotion/.remotion/verified.json")
p.write_text(json.dumps({"engine":"remotion","version":"4.0.400","preview":"540x960","final":"1080x1920","fps":30,"verified_by":"real_mp4_preview_and_export","scene_engine":"llm_react_jsx"}))
print("Remotion 4.0.400: real preview and final render verified.")
PYTEST
