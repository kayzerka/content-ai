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
# pip check examines every inherited distribution, including unrelated
# application packages. Validate the entire active Earshot dependency graph
# (including the listen extra) instead, without changing the bootstrap env.
"$PY" - <<'DEPCHECK'
from importlib.metadata import distribution, PackageNotFoundError
from pip._vendor.packaging.requirements import Requirement
from pip._vendor.packaging.utils import canonicalize_name
from pip._vendor.packaging.markers import default_environment

pending = [("earshot", frozenset({"listen"}))]
seen = set()
errors = set()
while pending:
    name, extras = pending.pop()
    key = (canonicalize_name(name), extras)
    if key in seen:
        continue
    seen.add(key)
    try:
        dist = distribution(name)
    except PackageNotFoundError:
        errors.add(f"Missing dependency: {name}")
        continue
    for raw in dist.requires or []:
        req = Requirement(raw)
        contexts = extras | {""}
        if req.marker and not any(req.marker.evaluate({**default_environment(), "extra": extra}) for extra in contexts):
            continue
        try:
            dep = distribution(req.name)
        except PackageNotFoundError:
            errors.add(f"{name} requires {req}, not installed")
            continue
        if req.specifier and not req.specifier.contains(dep.version, prereleases=True):
            errors.add(f"{name} requires {req}, installed {dep.version}")
        pending.append((req.name, frozenset(req.extras)))
if errors:
    raise SystemExit("Earshot dependency check failed:\n" + "\n".join(sorted(errors)))
print(f"Earshot listening dependency graph verified ({len({name for name, _ in seen})} distributions).")
DEPCHECK
ffmpeg -v error -y -f lavfi -i 'sine=frequency=440:sample_rate=48000' -t 0.6 "$DIR/smoke.wav"
ffmpeg -v error -y -f lavfi -i 'anoisesrc=color=pink:amplitude=0.15:sample_rate=48000:seed=42' -t 1.2 "$DIR/smoke-noise.wav"
"$PY" - "$DIR" <<'PYTEST'
import json,sys
from pathlib import Path
p=Path(sys.argv[1])
(p/"smoke-job.json").write_text(json.dumps({"operation":"smoke","path":str(p/"smoke.wav"),"noise_path":str(p/"smoke-noise.wav")}))
PYTEST
EARSHOT_THREADS="${EARSHOT_THREADS:-3}" CUDA_VISIBLE_DEVICES="" "$PY" "$ROOT/server/mobile_earshot_worker_v1.py" "$DIR/smoke-job.json" "$DIR/smoke-result.json"
"$PY" - "$DIR" "$PIN" <<'PYTEST'
import json,sys
from pathlib import Path
p=Path(sys.argv[1])
result=json.loads((p/"smoke-result.json").read_text())
assert result["rank"]["n_files"]==1 and result["realness"]["p_real"] is not None
assert result["non_tonal_realness"]["p_real"] is not None and result["numerics"]["contract"]==1
(p/"verified.json").write_text(json.dumps({"pin":sys.argv[2],"python":str(Path(sys.executable).resolve()),"torch":result["torch"],"numerics":result["numerics"]}))
print("Earshot rank + realness models actually executed on CPU.")
PYTEST
