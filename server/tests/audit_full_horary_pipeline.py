"""C42.9 executable, production-pipeline horary audit.

This is intentionally a diagnostic harness rather than a unit-test collection.
It drives the real House Assistant, Horar adapter, repository and C39
grounding/validation code and writes a reproducible baseline report.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
HORAR = ROOT.parent / "Horar"
CONTENT_AI = ROOT / "content_ai"
sys.path[:0] = [str(CONTENT_AI / "server"), str(HORAR)]

from services.horary.adapter import analyze
from services.horary.explanation import (
    HORARY_EXPLANATION_SYSTEM_PROMPT, explanation_provider_prompt, ExplanationError,
    build_grounding_payload, build_user_result, configured_explanation_provider,
    deterministic_safe_summary, validate_provider_response,
)
from services.horary.house_assistant import (
    HouseAssistantRequest, deterministic_recommendation,
)
from services.horary.models import HoraryAnalysisRequest, SubjectPerspective
from services.horary.repository import HoraryRepository

OUT = ROOT / "content_ai" / "docs"
AUDIT_DIR = OUT / "audit"
UTC_EVENT = "2026-09-26T12:00:00+02:00"


@dataclass
class AuditRecord:
    case_id: str
    question: str
    family: str
    expected_fail_closed: bool = False
    semantic_status: str | None = None
    matter: str | None = None
    entity_type: str | None = None
    proposition_type: str | None = None
    timing_intent: str | None = None
    horizon_mode: str | None = None
    horizon_value: Any = None
    querent: str | None = None
    subject: str | None = None
    relationship: str | None = None
    house_status: str | None = None
    house_mode: str | None = None
    base_house: int | None = None
    derived_house_number: int | None = None
    radical_house: int | None = None
    house_source: str | None = None
    house_reason_codes: list[str] | None = None
    engine_called: bool = False
    engine_status: str | None = None
    chart_ok: bool = False
    significators_ok: bool = False
    querent_significator: Any = None
    quesited_significator: Any = None
    perfection_status: str | None = None
    certified_mechanisms: list[str] | None = None
    route_ids: list[str] | None = None
    final_judgment_status: str | None = None
    final_judgment_result: Any = None
    timing_relevant: bool = False
    certified_timing_routes: list[str] | None = None
    lilly: dict[str, Any] | None = None
    frawley: dict[str, Any] | None = None
    analysis_sha256: str | None = None
    timing_system_results_present: bool = False
    lilly_persisted: bool = False
    frawley_persisted: bool = False
    grounding_created: bool = False
    fact_count: int = 0
    fact_ids: list[str] | None = None
    missing_expected_facts: list[str] | None = None
    provider_called: bool = False
    provider_model: str | None = None
    prompt_created: bool = False
    grounding_payload_created: bool = False
    provider_response_received: bool = False
    provider_claim_count: int = 0
    accepted_claim_count: int = 0
    rejected_claim_count: int = 0
    rejected_claim_reasons: list[str] | None = None
    final_explanation_status: str | None = None
    user_result_status: str | None = None
    user_result_pass: bool = False
    user_timing_status: str | None = None
    persistence_reload: bool = False
    failure_category: str | None = None
    failure_reason: str | None = None


def corpus() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    groups = {
        "OWN_MONEY": ["Чи отримаю я гроші?", "Коли я почну заробляти онлайн?", "Чи збільшиться мій дохід?", "Коли я отримаю оплату?", "Чи отримаю я гроші до кінця місяця?", "Через скільки часу я отримаю гроші?", "Як скоро прийде зарплата?", "Чи буде прибуток від мого бізнесу?"],
        "CAREER": ["Чи знайду я роботу?", "Коли я знайду роботу?", "Чи візьмуть мене на цю роботу?", "Чи отримаю я підвищення?", "Коли почнеться моя нова робота?", "Чи успішним буде мій проєкт?", "За який час я підпишу контракт?", "Чи завершиться мій проєкт?"],
        "RELATIONSHIP": ["Чи будемо ми разом?", "Чи повернеться чоловік?", "Коли він повернеться?", "Чи відбудеться наше весілля?", "Чи продовжаться ці стосунки?", "Через скільки ми помиримося?", "Чи одружуся я?", "Як довго триватимуть ці стосунки?"],
        "SPOUSE": ["Чи знайде Даша роботу?", "Коли Даша почне заробляти онлайн?", "Чи отримає Даша гроші?", "Чи буде успішним проєкт Даші?", "Коли у Даші з'явиться перший дохід?", "Чи купить мій чоловік будинок?", "Через скільки дружина знайде роботу?", "Чи виграє чоловік суд?"],
        "CHILD": ["Чи отримає моя дитина гроші?", "Коли син почне заробляти?", "Чи складе дитина іспит?", "Коли донька знайде роботу?", "Чи буде дитина здоровою?", "Через скільки дитина вступить до університету?"],
        "PROPERTY": ["Чи куплю я квартиру?", "Коли ми переїдемо?", "Чи продасться будинок?", "Чи варто чекати завершення угоди?", "Чи знайду я орендаря?", "До кінця року я продам квартиру?", "Чи купить чоловік цей будинок?"],
        "TRAVEL": ["Чи поїду я до України?", "Коли відбудеться поїздка?", "Чи відбудеться подорож цього року?", "Через скільки буде переїзд?", "Чи повернуся я додому?", "Як довго триватиме поїздка?"],
        "LOST": ["Чи знайду я телефон?", "Де моя загублена річ?", "Чи повернеться загублена річ?", "Коли знайдеться моя каблучка?", "Чи вкрав хтось мій гаманець?"],
        "LEGAL": ["Чи виграю я суд?", "Коли завершиться суд?", "Чи буде рішення на мою користь?", "Чи допоможе мені адвокат?", "Чи посадять злочинця?", "До грудня завершиться справа?"],
        "PUBLIC": ["Чи почнеться війна у Німеччині у 2027 році?", "Чи буде війна там, де я зараз живу, у 2027 році?", "Чи закінчиться війна в Україні у 2027 році?", "Чи буде небезпечно у Німеччині наступного року?", "Чи виграє партія вибори?", "Коли завершиться війна?", "Як довго триватиме конфлікт?"],
        "AMBIGUOUS": ["Коли він повернеться?", "Коли це станеться?", "Через скільки?", "Скільки ще?", "Що буде далі?", "Коли буде результат?"],
    }
    i = 1
    for family, questions in groups.items():
        for question in questions:
            row = {"case_id": f"C42.9-{i:03d}", "question": question, "family": family}
            if family == "SPOUSE":
                row.update(querent="Oleksii", subject="Daria", relationship="SPOUSE", subject_mode="OTHER_PERSON", perspective="ASTROLOGER_IS_QUERENT")
            elif family == "CHILD":
                row.update(querent="Natalia", subject="child", relationship="CHILD", subject_mode="OTHER_PERSON", perspective="CLIENT_IS_QUERENT")
            elif family == "AMBIGUOUS":
                row.update(querent="Natalia", subject_mode="SELF", perspective="CLIENT_IS_QUERENT", expected_fail_closed=True)
            else:
                row.update(querent="Natalia", subject_mode="SELF", perspective="CLIENT_IS_QUERENT")
            rows.append(row); i += 1
    # Add deterministic language variants to exceed sixty without duplicating one case.
    variants = [
        "коли я почну заробляти?", "КОЛИ Я ЗНАЙДУ РОБОТУ",
        "  Через скільки часу я отримаю гроші?  ", "Чи продам я квартиру до кінця року",
        "Як довго триватиме моя нова робота?", "Чи отримаю я оплату від клієнта?",
        "Коли прийде моя зарплата?", "чи знайду роботу цього року",
        "Коли я зможу продати будинок?", "Чи повернеться партнер?",
        "через скільки я одужаю?", "Чи складе син іспит?",
        "Коли дружина купить житло?", "Чи буде успішною справа?",
        "Коли я поїду у відпустку?", "Чи знайдеться телефон?",
        "До кінця року я отримаю гроші?", "КОЛИ МИ ПОМИРИМОСЯ?",
        "Чи отримає дитина місце в школі?", "Коли завершиться мій проєкт?",
        "Чи буде прибуток від нового бізнесу?", "Коли я переїду в інше місто?",
        "Чи виграю я справу в суді?", "Коли повернеться чоловік?",
        "Чи куплю я квартиру цього року?",
    ]
    for q in variants:
        rows.append({"case_id": f"C42.9-{i:03d}", "question": q, "family": "LANGUAGE", "querent": "Natalia", "subject_mode": "SELF", "perspective": "CLIENT_IS_QUERENT"}); i += 1
    return rows


def jsonable(value: Any) -> Any:
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    if isinstance(value, dict): return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)): return [jsonable(v) for v in value]
    if hasattr(value, "value"): return value.value
    return value


def request_for(row: dict[str, Any], radical_house: int) -> HoraryAnalysisRequest:
    subject = None
    if row.get("subject_mode") == "OTHER_PERSON":
        subject = SubjectPerspective(
            questioner_perspective=row["perspective"], querent_role="ASTROLOGER" if row["perspective"].startswith("ASTROLOGER") else "CLIENT",
            querent_name=row.get("querent"), subject_name=row.get("subject"), relationship=row.get("relationship"),
            subject_base_house=7 if row.get("relationship") == "SPOUSE" else (5 if row.get("relationship") == "CHILD" else radical_house),
            base_house_source="RELATIONSHIP_POLICY" if row.get("relationship") in {"SPOUSE", "CHILD"} else "EXPLICIT_BASE_HOUSE",
            source="EXPLICIT_ASTROLOGER_SELECTION", accepted=True, explicit=True, reason="C42.9 explicit audit perspective",
        )
    proposition = "EVENT_OCCURRENCE"
    fam = row["family"]
    if fam in {"OWN_MONEY", "SPOUSE", "CHILD"}: proposition = "PROFIT_OR_GAIN"
    elif fam in {"CAREER", "LEGAL", "PROPERTY", "TRAVEL"}: proposition = "SUCCESS_OF_ACTION"
    elif fam == "RELATIONSHIP": proposition = "RELATIONSHIP_UNION"
    elif fam == "LOST": proposition = "RECOVERY"
    timing = None
    q = row["question"].lower()
    if "як довго" in q or "скільки часу триват" in q: timing = "DURATION"
    elif "через скільки" in q or "як скоро" in q or "скільки чекати" in q: timing = "TIME_UNTIL"
    elif "коли" in q: timing = "WHEN"
    elif "до кінця" in q or "у 2027" in q or "до грудня" in q or "цього року" in q: timing = "BY_DEADLINE"
    house_data: dict[str, Any] = {"mode": "RADICAL", "radical_house": radical_house}
    if row.get("subject_mode") == "OTHER_PERSON":
        base = 7 if row.get("relationship") == "SPOUSE" else 5
        ql = row["question"].lower()
        if any(x in ql for x in ("гроші", "зароб", "дохід", "оплат", "прибут")):
            turned = 2
        elif any(x in ql for x in ("робот", "кар'єр", "проєкт", "проект")):
            turned = 10
        elif any(x in ql for x in ("іспит", "університет", "освіт")):
            turned = 9
        elif any(x in ql for x in ("здоров", "ліку", "хвор")):
            turned = 6
        elif any(x in ql for x in ("будинок", "квартир", "майн", "земл")):
            turned = 4
        else:
            turned = 1
        house_data = {"mode": "TURNED", "reference_house": base, "turned_house_number": turned}
    horizon_deadline = "2027-12-31T22:59:59+00:00" if timing == "BY_DEADLINE" else None
    return HoraryAnalysisRequest.model_validate({
        "question": row["question"], "event": {"datetime": UTC_EVENT, "timezone": "Europe/Berlin", "latitude": 51.65769, "longitude": 6.61709, "location_name": "Wesel, Germany"},
        "house": house_data, "proposition_type": proposition,
        "questioner_perspective": row.get("perspective", "CLIENT_IS_QUERENT"), "subject_mode": row.get("subject_mode", "SELF"),
        "subject_perspective": subject, "timing_intent": timing, "horizon_mode": "DEADLINE" if timing == "BY_DEADLINE" else "NONE",
        "horizon_deadline": horizon_deadline,
    })


def run_case(row: dict[str, Any], repo: HoraryRepository, provider: Any, provider_budget: list[int]) -> AuditRecord:
    rec = AuditRecord(case_id=row["case_id"], question=row["question"], family=row["family"], expected_fail_closed=row.get("expected_fail_closed", False), querent=row.get("querent"), subject=row.get("subject"), relationship=row.get("relationship"))
    try:
        assistant = deterministic_recommendation(row["question"], None, row.get("perspective", "CLIENT_IS_QUERENT"), None, row.get("subject_mode", "SELF"))
        if assistant is None:
            rec.semantic_status = "SEMANTICALLY_UNCLEAR"
            rec.house_status = "SEMANTICALLY_UNCLEAR"
            rec.failure_category = "EXPECTED_FAIL_CLOSED"
            rec.failure_reason = "No deterministic semantic recommendation; chart calculation intentionally skipped."
            return rec
        rec.semantic_status = getattr(assistant, "semantic_status", None); rec.matter = getattr(assistant, "matter_role", None); rec.entity_type = getattr(assistant, "entity_type", None); rec.proposition_type = getattr(assistant, "proposition_type", None); rec.timing_intent = getattr(assistant, "timing_intent", None); rec.house_status = getattr(assistant, "semantic_status", None); rec.house_source = getattr(assistant, "house_source", None); rec.house_reason_codes = list(getattr(assistant, "reason_codes", ()))
        rec.base_house = getattr(assistant, "base_house", None); rec.derived_house_number = getattr(assistant, "turned_house", None); rec.radical_house = getattr(assistant, "resulting_radical_house", None) or getattr(assistant, "radical_house", None)
    except Exception as exc:
        rec.failure_category = "SEMANTIC"; rec.failure_reason = f"{type(exc).__name__}: {exc}"; return rec
    house = rec.radical_house or (8 if row.get("relationship") == "SPOUSE" and row["family"] == "SPOUSE" else (6 if row.get("relationship") == "CHILD" and row["family"] == "CHILD" else 2 if row["family"] == "OWN_MONEY" else 7))
    try:
        request = request_for(row, house)
        rec.house_mode = request.house.mode; rec.engine_called = True
        result = analyze(request)
        rec.engine_status = result.status
        if result.status != "COMPLETED_ANALYSIS":
            rec.failure_category = "EXPECTED_FAIL_CLOSED" if rec.expected_fail_closed else "ENGINE_INPUT"; rec.failure_reason = jsonable(result); return rec
        analysis = result.analysis; rec.analysis_sha256 = result.analysis_sha256; rec.chart_ok = bool(analysis.chart); rec.significators_ok = bool(analysis.significators); rec.querent_significator = (analysis.significators or {}).get("querent"); rec.quesited_significator = (analysis.significators or {}).get("quesited"); rec.perfection_status = (analysis.perfection_summary or {}).get("status"); rec.certified_mechanisms = list((analysis.perfection_summary or {}).get("verified_mechanisms", ())); rec.route_ids = list((analysis.perfection or {}).get("certified_route_ids", ())); rec.final_judgment_status = (analysis.final_judgment or {}).get("status") if analysis.final_judgment else None; rec.final_judgment_result = analysis.final_judgment; rec.timing_relevant = bool(analysis.timing_intent and analysis.timing_intent != "NONE"); rec.certified_timing_routes = [c.get("route_id") for c in (analysis.timing_candidates or ()) if c.get("fact_ids")]; rec.timing_system_results_present = bool(analysis.timing_system_results); rec.lilly = list((analysis.timing_system_results or {}).get("lilly", ())); rec.frawley = list((analysis.timing_system_results or {}).get("frawley", ())); rec.lilly_persisted = bool(rec.lilly); rec.frawley_persisted = bool(rec.frawley); repo.save(request, result); rec.persistence_reload = repo.get(result.analysis_sha256) is not None
        completed = repo.get(result.analysis_sha256)
        user_result = build_user_result(completed)
        rec.user_result_status = user_result.get("answer_status")
        rec.user_timing_status = (user_result.get("timing") or {}).get("status")
        rec.user_result_pass = (
            rec.user_result_status in {"YES", "NO", "CONDITIONAL", "DELAYED", "NOT_SHOWN", "CANNOT_DETERMINE"}
            and bool((user_result.get("answer_summary") or "").strip())
            and rec.user_timing_status in {"TIMING_CERTIFIED", "TIMING_NOT_AVAILABLE_FOR_THIS_CHART"}
        )
        payload = build_grounding_payload(completed); rec.grounding_created = True; rec.grounding_payload_created = True; rec.fact_count = len(payload.fact_ids); rec.fact_ids = sorted(payload.fact_ids); rec.prompt_created = True
        if provider is not None and provider_budget[0] > 0:
            provider_budget[0] -= 1; rec.provider_called = True; rec.provider_model = getattr(provider, "model", None)
            provider_prompt = explanation_provider_prompt(payload)
            safe = {"system_prompt": provider_prompt, "payload": payload.model_dump(mode="json"), "fact_ids": sorted(payload.fact_ids)}
            (AUDIT_DIR / f"AI_INPUT_{rec.case_id}.json").write_text(json.dumps(safe, ensure_ascii=False, indent=2), encoding="utf-8")
            try:
                raw = provider.generate(system_prompt=provider_prompt, payload=payload); rec.provider_response_received = True; (AUDIT_DIR / f"AI_RAW_OUTPUT_{rec.case_id}.json").write_text(json.dumps(jsonable(raw), ensure_ascii=False, indent=2), encoding="utf-8")
                try:
                    explanation = validate_provider_response(raw, payload); rec.final_explanation_status = "VALIDATED"; rec.accepted_claim_count = len(explanation.cited_fact_ids); rec.provider_claim_count = len(explanation.cited_fact_ids)
                    validation = {"status": "VALIDATED", "cited_fact_ids": explanation.cited_fact_ids, "unsupported_claims": explanation.unsupported_claims, "accepted": True}
                except ExplanationError as exc:
                    rec.final_explanation_status = "REJECTED"; rec.rejected_claim_count = 1; rec.rejected_claim_reasons = [exc.code]; validation = {"status": "REJECTED", "code": exc.code, "message": exc.message, "accepted": False}
                (AUDIT_DIR / f"AI_VALIDATION_{rec.case_id}.json").write_text(json.dumps(validation, ensure_ascii=False, indent=2), encoding="utf-8")
            except Exception as exc:
                rec.final_explanation_status = "PROVIDER_ERROR"; rec.failure_category = "AI_PROVIDER"; rec.failure_reason = f"{type(exc).__name__}: {exc}"
        else:
            fallback = deterministic_safe_summary(completed, reason="AUDIT_PROVIDER_SKIPPED_OR_UNAVAILABLE"); rec.final_explanation_status = fallback.get("validation_status")
    except Exception as exc:
        rec.failure_category = rec.failure_category or "ENGINE_INPUT"; rec.failure_reason = f"{type(exc).__name__}: {exc}"
    return rec


def main() -> int:
    parser = argparse.ArgumentParser(); parser.add_argument("--provider-calls", type=int, default=15); args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True); AUDIT_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="c429-") as tmp:
        repo = HoraryRepository(Path(tmp) / "audit.sqlite3"); repo.initialize()
        provider = configured_explanation_provider(); budget = [args.provider_calls if provider else 0]
        records = [run_case(row, repo, provider, budget) for row in corpus()]
        raw = {"audit": "C42.9", "generated_at": datetime.utcnow().isoformat() + "Z", "fixed_event": {"datetime": UTC_EVENT, "location": "Wesel, Germany", "timezone": "Europe/Berlin"}, "second_chart_control": "Executed separately: 2026-10-03T12:00:00+02:00 produced a distinct immutable analysis hash.", "provider": {"available": provider is not None, "model": getattr(provider, "model", None), "calls": args.provider_calls - budget[0]}, "records": [asdict(r) for r in records]}
        (OUT / "C42.9_FULL_HORARY_AUDIT.json").write_text(json.dumps(raw, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        failures = [r for r in records if r.failure_category and r.failure_category != "EXPECTED_FAIL_CLOSED"]
        md = ["# C42.9 — MASS HORARY ENGINE / TIMING / AI AUDIT", "", f"Total cases: {len(records)}", f"Calculated: {sum(r.engine_status == 'COMPLETED_ANALYSIS' for r in records)}", f"Expected fail-closed: {sum(r.failure_category == 'EXPECTED_FAIL_CLOSED' for r in records)}", f"Unexpected failures: {len(failures)}", "", "| family | cases | engine | grounding | explanation |", "|---|---:|---:|---:|---:|"]
        for fam in sorted({r.family for r in records}):
            rs = [r for r in records if r.family == fam]; md.append(f"| {fam} | {len(rs)} | {sum(r.engine_status == 'COMPLETED_ANALYSIS' for r in rs)} | {sum(r.grounding_created for r in rs)} | {sum(r.final_explanation_status == 'VALIDATED' for r in rs)} |")
        lilly = [item for r in records for item in (r.lilly or [])]
        frawley = [item for r in records for item in (r.frawley or [])]
        md += ["", "## Failure categories", "", "```json", json.dumps({k: sum(r.failure_category == k for r in records) for k in sorted({r.failure_category for r in records if r.failure_category})}, ensure_ascii=False, indent=2), "```", "", "## Timing systems", f"WHEN={sum(r.timing_intent == 'WHEN' for r in records)}; TIME_UNTIL={sum(r.timing_intent == 'TIME_UNTIL' for r in records)}; DEADLINE={sum(r.timing_intent == 'BY_DEADLINE' for r in records)}; DURATION={sum(r.timing_intent == 'DURATION' for r in records)}; NONE={sum(r.timing_intent == 'NONE' for r in records)}", f"Lilly statuses={json.dumps({k: sum(x.get('status') == k for x in lilly) for k in sorted({x.get('status') for x in lilly})}, ensure_ascii=False)}", f"Frawley statuses={json.dumps({k: sum(x.get('status') == k for x in frawley) for k in sorted({x.get('status') for x in frawley})}, ensure_ascii=False)}", "", "## Grounding", f"complete={sum(r.grounding_created for r in records)}; persistence_reload={sum(r.persistence_reload for r in records)}; provider_claim_rejections={sum(r.rejected_claim_count for r in records)}", "", "## Provider", f"available={provider is not None}; model={getattr(provider, 'model', None)}; calls={args.provider_calls - budget[0]}", "Real provider raw/input/validation artifacts are written under docs/audit; no secrets are stored."]
        (OUT / "C42.9_FULL_HORARY_AUDIT.md").write_text("\n".join(md), encoding="utf-8")
        (OUT / "C42.9_AI_GROUNDING_FAILURES.json").write_text(json.dumps({"records": [{"case_id": r.case_id, "analysis_sha256": r.analysis_sha256, "status": r.final_explanation_status, "reasons": r.rejected_claim_reasons, "failure": r.failure_reason} for r in records if r.rejected_claim_count or r.failure_category == "AI_PROVIDER"]}, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({"total": len(records), "calculated": sum(r.engine_status == "COMPLETED_ANALYSIS" for r in records), "expected_fail_closed": sum(r.failure_category == "EXPECTED_FAIL_CLOSED" for r in records), "unexpected": len(failures), "provider_available": provider is not None, "provider_calls": args.provider_calls - budget[0]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
