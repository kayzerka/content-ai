"""C42.10B real Engine-generated Direct timing certification audit."""
from __future__ import annotations
import json, sys, tempfile
from datetime import datetime, timezone
from pathlib import Path
sys.path[:0] = [str(Path(__file__).resolve().parents[2] / "server"), str(Path(__file__).resolve().parents[3] / "Horar")]

from services.horary.adapter import analyze
from services.horary.explanation import (build_grounding_payload, configured_explanation_provider,
    explanation_provider_prompt, validate_provider_response, ExplanationError)
from services.horary.models import HoraryAnalysisRequest
from services.horary.repository import HoraryRepository

ROUTE = "DIRECT:1234035de67b6152b03e18867e61f2a8d10a57d8e4ed5ed00a9ab10ec28187cf"
BASE = {
    "question": "Коли станеться подія?",
    "event": {"datetime": "2026-01-01T17:00:00+01:00", "timezone": "Europe/Berlin", "latitude": 51.65769, "longitude": 6.61709, "location_name": "Wesel, Germany"},
    "house": {"mode": "RADICAL", "radical_house": 7},
    "proposition_type": "EVENT_OCCURRENCE", "questioner_perspective": "CLIENT_IS_QUERENT", "timing_intent": "WHEN",
}

def req(*, lilly=None, frawley=None):
    data = dict(BASE)
    if lilly is not None: data["lilly_timing_inputs"] = lilly
    if frawley is not None: data["frawley_timing_inputs"] = frawley
    return HoraryAnalysisRequest.model_validate(data)

def lilly(unit="DAYS"):
    return [{"route_id": ROUTE, "matter_scale": "MEDIUM", "selected_unit": unit, "source": "ASTROLOGER_JUDGMENT", "accepted": True, "reason": "TEST_ACCEPTED_HUMAN_JUDGMENT"}]

def frawley():
    return [{"route_id": ROUTE, "applying_planet": "Moon", "applying_planet_source": "ASTROLOGER_JUDGMENT", "applying_planet_accepted": True, "applying_planet_reason": "TEST_ACCEPTED_HUMAN_JUDGMENT", "candidate_unit_range": {"short_unit": "DAYS", "middle_unit": "WEEKS", "long_unit": "MONTHS", "source": "ASTROLOGER_JUDGMENT", "accepted": True, "reason": "TEST_ACCEPTED_HUMAN_JUDGMENT"}, "volition": {"state": "NATURAL_PROCESS", "source": "ASTROLOGER_JUDGMENT", "accepted": True, "reason": "TEST_ACCEPTED_HUMAN_JUDGMENT"}}]

def main():
    cases = [
        ("NO_JUDGMENT", req()),
        ("BOTH_CERTIFIED_DISAGREE", req(lilly=lilly("DAYS"), frawley=frawley())),
        ("LILLY_ONLY", req(lilly=lilly("MONTHS"))),
        ("FRAWLEY_ONLY", req(frawley=frawley())),
        ("LILLY_WEEKS", req(lilly=lilly("WEEKS"), frawley=frawley())),
        ("LILLY_YEARS", req(lilly=lilly("YEARS"), frawley=frawley())),
    ]
    out = {"fixture": {"datetime": BASE["event"]["datetime"], "timezone": "Europe/Berlin", "latitude": BASE["event"]["latitude"], "longitude": BASE["event"]["longitude"], "house": 7, "route_id": ROUTE, "applying_planet": "Moon", "receiver": "Saturn", "raw_arc_deg": 9.472779634225276}, "test_judgment_source": "TEST_ACCEPTED_HUMAN_JUDGMENT", "cases": [], "provider": {"available": False, "calls": 0}}
    provider = configured_explanation_provider(); out["provider"].update(available=provider is not None, model=getattr(provider, "model", None))
    root = Path(__file__).resolve().parents[2] / "docs"; root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="c4210-") as tmp:
        repo = HoraryRepository(Path(tmp) / "timing.sqlite"); repo.initialize()
        for name, request in cases:
            result = analyze(request); item = {"case_id": name, "analysis_status": result.status}
            if result.status == "COMPLETED_ANALYSIS":
                a = result.analysis; item.update({"analysis_sha256": result.analysis_sha256, "lilly": list((a.timing_system_results or {}).get("lilly", ())), "frawley": list((a.timing_system_results or {}).get("frawley", ()))})
                repo.save(request, result); reloaded = repo.get(result.analysis_sha256); item["reload_equal"] = reloaded.analysis.model_dump(mode="json") == a.model_dump(mode="json")
                try:
                    payload = build_grounding_payload(reloaded); item["grounding_fact_ids"] = sorted(payload.fact_ids); item["timing_fact_ids"] = sorted(x for x in payload.fact_ids if x.startswith("TIMING:"))
                    if provider is not None and name == "BOTH_CERTIFIED_DISAGREE":
                        raw = provider.generate(system_prompt=explanation_provider_prompt(payload), payload=payload); out["provider"]["calls"] += 1
                        (root / "audit" / "AI_RAW_OUTPUT_C42.10_BOTH_CERTIFIED.json").write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")
                        try: validate_provider_response(raw, payload); item["provider_validation"] = "VALIDATED"
                        except ExplanationError as exc: item["provider_validation"] = exc.code
                except ExplanationError as exc: item["grounding_error"] = exc.code
            out["cases"].append(item)
    (root / "C42.10_DUAL_TIMING_E2E.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    lines=["# C42.10 — REAL DUAL TIMING E2E", "", f"Fixture route: `{ROUTE}`", "", "| case | Lilly | Frawley | reload |", "|---|---|---|---|"]
    for x in out["cases"]:
        ls=", ".join(str(y.get("status")) for y in x.get("lilly",[])); fs=", ".join(str(y.get("status")) for y in x.get("frawley",[])); lines.append(f"| {x['case_id']} | {ls or '—'} | {fs or '—'} | {x.get('reload_equal','—')} |")
    lines += ["", f"Real provider calls: {out['provider']['calls']}", "Human inputs are explicitly marked TEST_ACCEPTED_HUMAN_JUDGMENT.", "Lilly and Frawley branches are persisted independently."]
    (root / "C42.10_DUAL_TIMING_E2E.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps(out["provider"], ensure_ascii=False))

if __name__ == "__main__": main()
