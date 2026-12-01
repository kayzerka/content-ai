"""Run the actual Earshot listening models in the isolated local runtime."""
import json
import os
import sys
import hashlib
from pathlib import Path
from mobile_earshot_numerics_v1 import NUMERICS_CONTRACT, configure_fft, require_finite_json

def configure_runtime():
    # Torch initialization must happen before the FFT checks, and Earshot /
    # librosa must import after the verified NumPy FFT interface is selected.
    os.environ.setdefault("EARSHOT_PRECISION", "fp32")
    import torch
    import numpy as np
    import scipy
    backend = configure_fft()
    from earshot import config
    runtime = Path(os.environ.get("MOBILE_EARSHOT_HOME",
        str(Path(__file__).resolve().parent / "mobile_earshot" / ".runtime")))
    identity = hashlib.sha256(
        f"{NUMERICS_CONTRACT}|{backend}|{np.__version__}|{scipy.__version__}|{torch.__version__}|{config.PRECISION}".encode()
    ).hexdigest()[:16]
    # Keep downloaded HF model weights; do not reuse potentially bad scores
    # or embeddings from the previous numeric runtime.
    config.EMB_CACHE = str(runtime / "verified-embeddings" / identity)
    config.ensure_dirs()
    print(f"Earshot FFT backend verified: {backend}; precision={config.PRECISION}", flush=True)
    return {"contract": NUMERICS_CONTRACT, "fft": backend, "numpy": np.__version__,
            "scipy": scipy.__version__, "torch": torch.__version__, "precision": config.PRECISION}

def listen(job, numerics):
    from earshot import api
    if job["operation"] == "rank":
        result = {}
        for key, group in job["groups"].items():
            ranked = api.rank(group["paths"], group["query"], top=len(group["paths"]))
            require_finite_json(ranked, f"rank.{key}")
            for row in ranked["results"]:
                if row["verdict"] in ("strong", "plausible") and not row.get("near_silent"):
                    real = api.realness(row["path"])
                    require_finite_json(real, "realness")
                    row["realness"] = {k: real.get(k) for k in ("p_real","verdict","why","evidence")}
            result[key] = ranked
        return result
    if job["operation"] == "timeline":
        return api.timeline(job["path"], cues=job["cues"], detail="high")
    if job["operation"] == "smoke":
        import torch
        x = torch.tensor([2.,3.], device="cpu")
        assert float((x*x).sum()) == 13.
        ranked = api.rank([job["path"]], "a short pure sine tone", top=1)
        if ranked.get("n_files") != 1 or not ranked.get("results"):
            raise RuntimeError("Earshot rank did not analyse the smoke recording")
        real = api.realness(job["path"], cache=False)
        require_finite_json(ranked, "smoke.rank")
        require_finite_json(real, "smoke.realness")
        if real.get("p_real") is None:
            raise RuntimeError("Earshot realness did not return a score")
        # A non-tonal fixture also exercises the realness head, not just
        # Earshot's special pure-tone rule.
        other = api.realness(job["noise_path"], cache=False)
        require_finite_json(other, "smoke.non_tonal_realness")
        if other.get("p_real") is None:
            raise RuntimeError("Earshot non-tonal realness did not return a score")
        return {"torch":torch.__version__, "rank":ranked, "realness":real,
                "non_tonal_realness":other, "numerics":numerics}
    raise ValueError("unknown Earshot operation")

if __name__ == "__main__":
    numerics = configure_runtime()
    result = listen(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")), numerics)
    require_finite_json(result)
    Path(sys.argv[2]).write_text(json.dumps(result,ensure_ascii=False,allow_nan=False),encoding="utf-8")
