#!/bin/bash
# Keep listening dependencies isolated from Whisper, TTS, vision and the editor.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export MOBILE_EARSHOT_HOME="${MOBILE_EARSHOT_HOME:-$ROOT/server/mobile_earshot/.runtime}"
DIR="$MOBILE_EARSHOT_HOME"
PIN=7a7f7c5c70d4a763a1eca4b3666af7c77e313f97
BOOT="${MOBILE_EARSHOT_BOOTSTRAP:-python3.11}"
mkdir -p "$DIR"
rm -f "$DIR/verified.json"
command -v ffmpeg >/dev/null
command -v ffprobe >/dev/null
"$BOOT" -m venv "$DIR/venv"
PY="$DIR/venv/bin/python"
# Optional: reuse a verified compatible custom Intel torch wheel from an
# existing environment without installing or upgrading anything in that environment.
if [ "${MOBILE_EARSHOT_REUSE_BOOTSTRAP_SITE:-0}" = "1" ]; then
  BASE_SITE="$("$BOOT" -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')"
  SITE="$("$PY" -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')"
  printf '%s\n' "$BASE_SITE" > "$SITE/earshot-bootstrap.pth"
fi
"$PY" -m pip install "earshot[listen] @ git+https://github.com/Leonxlnx/earshot.git@$PIN"
"$PY" -m pip check
ffmpeg -v error -y -f lavfi -i 'sine=frequency=440:sample_rate=48000' -t 0.6 "$DIR/smoke.wav"
"$PY" - "$DIR" <<'PYTEST'
import json,sys
from pathlib import Path
p=Path(sys.argv[1])
(p/"smoke-job.json").write_text(json.dumps({"operation":"smoke","path":str(p/"smoke.wav")}))
PYTEST
EARSHOT_THREADS="${EARSHOT_THREADS:-3}" CUDA_VISIBLE_DEVICES="" "$PY" "$ROOT/server/mobile_earshot_worker_v1.py" "$DIR/smoke-job.json" "$DIR/smoke-result.json"
"$PY" - "$DIR" "$PIN" <<'PYTEST'
import json,sys
from pathlib import Path
p=Path(sys.argv[1])
result=json.loads((p/"smoke-result.json").read_text())
assert result["rank"]["n_files"]==1 and result["realness"]["p_real"] is not None
(p/"verified.json").write_text(json.dumps({"pin":sys.argv[2],"python":str(Path(sys.executable).resolve()),"torch":result["torch"]}))
print("Earshot rank + realness models actually executed on CPU.")
PYTEST
