"""Run the actual Earshot listening models in the isolated local runtime."""
import json
import sys
from pathlib import Path
from earshot import api

def listen(job):
    if job["operation"] == "rank":
        result = {}
        for key, group in job["groups"].items():
            ranked = api.rank(group["paths"], group["query"], top=len(group["paths"]))
            for row in ranked["results"]:
                if row["verdict"] in ("strong", "plausible") and not row.get("near_silent"):
                    real = api.realness(row["path"])
                    row["realness"] = {k: real.get(k) for k in ("p_real","verdict","why","evidence")}
            result[key] = ranked
        return result
    if job["operation"] == "timeline":
        return api.timeline(job["path"], cues=job["cues"], detail="normal")
    if job["operation"] == "smoke":
        import torch
        x = torch.tensor([2.,3.], device="cpu")
        assert float((x*x).sum()) == 13.
        ranked = api.rank([job["path"]], "a short pure sine tone", top=1)
        if ranked.get("n_files") != 1 or not ranked.get("results"):
            raise RuntimeError("Earshot rank did not analyse the smoke recording")
        real = api.realness(job["path"])
        if real.get("p_real") is None:
            raise RuntimeError("Earshot realness did not return a score")
        return {"torch":torch.__version__, "rank":ranked, "realness":real}
    raise ValueError("unknown Earshot operation")

if __name__ == "__main__":
    result = listen(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
    Path(sys.argv[2]).write_text(json.dumps(result,ensure_ascii=False,allow_nan=False),encoding="utf-8")
