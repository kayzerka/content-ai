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
# A bootstrap venv may itself inherit torch from its base interpreter (e.g.
# conda on Intel macOS). Its own purelib alone does not include that torch.
# Reuse both the base site and the bootstrap venv site, but install only into
# the new Earshot environment.
REUSE="${MOBILE_EARSHOT_REUSE_BOOTSTRAP_SITE:-0}"
export PYTHONNOUSERSITE=1
if [ "$REUSE" = "1" ]; then
  "$BOOT" -m venv --system-site-packages "$DIR/venv"
else
  "$BOOT" -m venv "$DIR/venv"
fi
PY="$DIR/venv/bin/python"
SITE="$("$PY" -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')"
rm -f "$SITE/earshot-bootstrap.pth"
if [ "$REUSE" = "1" ]; then
  BASE_SITE="$("$BOOT" -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')"
  if [ "$BASE_SITE" != "$SITE" ]; then
    printf '%s\n' "$BASE_SITE" > "$SITE/earshot-bootstrap.pth"
  fi
  # Prove both importability and pip-visible metadata before asking pip to
  # resolve the listen extra. Intel macOS has no official recent torch wheels.
  "$PY" - <<'TORCHCHECK'
import sys
import importlib.metadata as md
from pip._vendor.packaging.version import Version
try:
    import torch
    installed = md.version("torch")
    actual = torch.__version__
    if Version(installed) < Version("2.6") or Version(actual) < Version("2.6"):
        raise RuntimeError(f"Earshot requires torch>=2.6; imported={actual}, metadata={installed}")
    if Version(installed).base_version != Version(actual).base_version:
        raise RuntimeError(f"Torch import/metadata mismatch: {actual} vs {installed}")
    x = torch.tensor([2., 3.], device="cpu")
    if float((x*x).sum()) != 13.:
        raise RuntimeError("CPU tensor smoke test failed")
    print(f"Earshot inherited torch {actual} ({torch.__file__})")
    print(f"Distribution metadata: {installed}; base interpreter: {sys.base_prefix}")
except Exception as exc:
    raise SystemExit(f"Cannot reuse bootstrap torch: {exc}. Use the original conda interpreter as MOBILE_EARSHOT_BOOTSTRAP; do not downgrade torch.")
TORCHCHECK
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
