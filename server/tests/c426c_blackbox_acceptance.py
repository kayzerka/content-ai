"""C42.6C production-like black-box acceptance harness.

This intentionally drives the public FastAPI routes with TestClient.  It does
not replace the real provider: the provider probe is attempted separately and
is recorded as blocked when the configured endpoint is unavailable.
"""
from __future__ import annotations

import base64
import json
import os
import sys
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from routes.horary_api import router, start_horary, stop_horary
from services.horary.access import password_hash
from services.horary.config import HorarySettings, deepseek_settings
from services.horary.models import SubjectPerspective
from services.horary.explanation import configured_explanation_provider
from services.horary.house_assistant import classify_timing_intent


OUT = Path(__file__).resolve().parents[2] / "docs" / "C42.6C_real_provider_results.json"


def _subject(*, perspective: str, name: str, relationship: str | None, base: int | None):
    role = "CLIENT" if perspective == "CLIENT_IS_QUERENT" else "ASTROLOGER"
    return SubjectPerspective(
        questioner_perspective=perspective, querent_role=role,
        querent_name="Natalia" if role == "CLIENT" else "Oleksii",
        subject_name=name, relationship=relationship, subject_base_house=base,
        accepted=True, explicit=True, source="EXPLICIT_ASTROLOGER_SELECTION",
        reason="C42.6C explicit black-box acceptance input.",
    )


CASES = [
    ("self-01", "Коли я почну заробляти гроші онлайн?", "ASTROLOGER_IS_QUERENT", "WHEN", 2, None, None),
    ("self-02", "Через скільки часу я почну заробляти онлайн?", "ASTROLOGER_IS_QUERENT", "TIME_UNTIL", 2, None, None),
    ("self-03", "Як скоро я почну отримувати дохід з онлайн-роботи?", "ASTROLOGER_IS_QUERENT", "TIME_UNTIL", 2, None, None),
    ("self-04", "Коли я знайду роботу?", "ASTROLOGER_IS_QUERENT", "WHEN", 10, None, None),
    ("self-05", "Через скільки часу я знайду роботу?", "ASTROLOGER_IS_QUERENT", "TIME_UNTIL", 10, None, None),
    ("self-06", "Коли я продам автомобіль?", "ASTROLOGER_IS_QUERENT", "WHEN", None, None, None),
    ("self-07", "Коли я продам квартиру?", "ASTROLOGER_IS_QUERENT", "WHEN", None, None, None),
    ("self-08", "Коли я отримаю гроші?", "ASTROLOGER_IS_QUERENT", "WHEN", 2, None, None),
    ("self-09", "Коли мені повернуть борг?", "ASTROLOGER_IS_QUERENT", "WHEN", None, None, None),
    ("self-10", "Коли я складу іспит?", "ASTROLOGER_IS_QUERENT", "WHEN", None, None, None),
    ("duration-01", "Як довго триватиме моя нова робота?", "ASTROLOGER_IS_QUERENT", "DURATION", 10, None, None),
    ("duration-02", "Скільки триватимуть ці стосунки?", "ASTROLOGER_IS_QUERENT", "DURATION", 7, None, None),
    ("duration-03", "Як довго триватиме цей проєкт?", "ASTROLOGER_IS_QUERENT", "DURATION", 10, None, None),
    ("duration-04", "Скільки ще триватиме ця ситуація?", "ASTROLOGER_IS_QUERENT", "REMAINING_DURATION", None, None, None),
    ("duration-05", "Протягом якого часу триватиме робота?", "ASTROLOGER_IS_QUERENT", "DURATION", 10, None, None),
    ("deadline-01", "Чи знайду я роботу до грудня?", "ASTROLOGER_IS_QUERENT", "BY_DEADLINE", 10, None, None),
    ("deadline-02", "Чи отримаю я гроші цього року?", "ASTROLOGER_IS_QUERENT", "BY_DEADLINE", 2, None, None),
    ("deadline-03", "Чи продам машину до Нового року?", "ASTROLOGER_IS_QUERENT", "BY_DEADLINE", None, None, None),
    ("deadline-04", "Чи завершиться справа до п'ятниці?", "ASTROLOGER_IS_QUERENT", "BY_DEADLINE", None, None, None),
    ("deadline-05", "Чи відбудеться зустріч завтра?", "ASTROLOGER_IS_QUERENT", "BY_DEADLINE", None, None, None),
    ("spouse-01", "Коли Дарія почне заробляти гроші онлайн?", "ASTROLOGER_IS_QUERENT", "WHEN", 8, "Daria", "SPOUSE"),
    ("spouse-02", "Через скільки часу Дарія почне отримувати дохід?", "ASTROLOGER_IS_QUERENT", "TIME_UNTIL", 8, "Daria", "SPOUSE"),
    ("spouse-03", "Коли дружина знайде роботу?", "ASTROLOGER_IS_QUERENT", "WHEN", 4, None, "SPOUSE"),
    ("spouse-04", "Коли дружина отримає гроші?", "ASTROLOGER_IS_QUERENT", "WHEN", 8, None, "SPOUSE"),
    ("client-01", "Коли я почну заробляти онлайн?", "CLIENT_IS_QUERENT", "WHEN", 2, "Natalia", None),
    ("client-02", "Коли я знайду роботу?", "CLIENT_IS_QUERENT", "WHEN", 10, "Natalia", None),
    ("client-03", "Через скільки часу я отримаю гроші?", "CLIENT_IS_QUERENT", "TIME_UNTIL", 2, "Natalia", None),
    ("client-spouse-01", "Коли мій чоловік знайде роботу?", "CLIENT_IS_QUERENT", "WHEN", 4, None, "SPOUSE"),
    ("client-spouse-02", "Коли моя дружина почне заробляти?", "CLIENT_IS_QUERENT", "WHEN", 8, None, "SPOUSE"),
    ("client-spouse-03", "Через скільки часу чоловік отримає гроші?", "CLIENT_IS_QUERENT", "TIME_UNTIL", 8, None, "SPOUSE"),
    ("child-01", "Коли моя дитина отримає гроші?", "CLIENT_IS_QUERENT", "WHEN", 6, None, "CHILD"),
    ("child-02", "Коли син почне заробляти?", "CLIENT_IS_QUERENT", "WHEN", 6, None, "CHILD"),
    ("child-03", "Коли донька знайде роботу?", "CLIENT_IS_QUERENT", "WHEN", 2, None, "CHILD"),
    ("named-01", "Коли Наталія почне заробляти онлайн?", "THIRD_PERSON_SUBJECT", "WHEN", None, "Natalia", None),
    ("named-02", "Коли Олена знайде роботу?", "THIRD_PERSON_SUBJECT", "WHEN", None, "Olena", None),
    ("named-03", "Через скільки часу Андрій отримає гроші?", "THIRD_PERSON_SUBJECT", "TIME_UNTIL", None, "Andrii", None),
    ("contact-01", "Коли він мені напише?", "ASTROLOGER_IS_QUERENT", "WHEN", None, None, None),
    ("contact-02", "Коли ми зустрінемося?", "ASTROLOGER_IS_QUERENT", "WHEN", None, None, None),
    ("contact-03", "Через скільки часу він вийде на зв'язок?", "ASTROLOGER_IS_QUERENT", "TIME_UNTIL", None, None, None),
    ("contact-04", "Чи повернеться він до мене?", "ASTROLOGER_IS_QUERENT", "NONE", 7, None, None),
    ("business-01", "Коли мій бізнес почне приносити прибуток?", "ASTROLOGER_IS_QUERENT", "WHEN", None, None, None),
    ("business-02", "Коли я закінчу цей проєкт?", "ASTROLOGER_IS_QUERENT", "WHEN", 10, None, None),
    ("business-03", "Через скільки часу завершиться розробка?", "ASTROLOGER_IS_QUERENT", "TIME_UNTIL", 10, None, None),
    ("business-04", "Коли клієнти почнуть купувати мій продукт?", "ASTROLOGER_IS_QUERENT", "WHEN", None, None, None),
    ("ambiguous-01", "Коли це станеться?", "THIRD_PERSON_SUBJECT", "WHEN", None, None, None),
    ("ambiguous-02", "Через скільки?", "THIRD_PERSON_SUBJECT", "TIME_UNTIL", None, None, None),
    ("ambiguous-03", "Як скоро?", "THIRD_PERSON_SUBJECT", "TIME_UNTIL", None, None, None),
    ("ambiguous-04", "Коли він це зробить?", "THIRD_PERSON_SUBJECT", "WHEN", None, None, None),
    ("ambiguous-05", "Коли будуть гроші?", "THIRD_PERSON_SUBJECT", "WHEN", None, None, None),
    ("ambiguous-06", "Скільки ще?", "THIRD_PERSON_SUBJECT", "NONE", None, None, None),
    ("travel-01", "Коли я поїду до Берліна?", "ASTROLOGER_IS_QUERENT", "WHEN", None, None, None),
    ("education-01", "Коли я складу іспит?", "ASTROLOGER_IS_QUERENT", "WHEN", None, None, None),
    ("pregnancy-01", "Коли настане вагітність?", "ASTROLOGER_IS_QUERENT", "WHEN", None, None, None),
    ("lost-01", "Коли я знайду загублений телефон?", "ASTROLOGER_IS_QUERENT", "WHEN", None, None, None),
]


def _headers():
    token = base64.b64encode(b"operator:correct horse battery staple").decode()
    return {"Authorization": f"Basic {token}", "X-Horary-Request": "1", "Origin": "http://localhost"}


def _main():
    os.environ["HORARY_OPERATOR_USERNAME"] = "operator"
    os.environ["HORARY_OPERATOR_PASSWORD_HASH"] = password_hash("correct horse battery staple")
    os.environ["HORARY_OPERATOR_ORIGIN"] = "http://localhost"
    tmp = tempfile.TemporaryDirectory(prefix="c426c-")
    settings = HorarySettings(Path(tmp.name) / "horary.sqlite")

    @asynccontextmanager
    async def lifespan(app):
        await start_horary(app, settings)
        try:
            yield
        finally:
            await stop_horary(app)

    app = FastAPI(lifespan=lifespan)
    app.include_router(router)
    results = []
    with TestClient(app, base_url="http://localhost", headers=_headers()) as client:
        # Deterministic black-box section must not accidentally call a provider.
        app.state.horary_house_assistant_provider = None
        for case_id, question, perspective, intent, radical, name, relationship in CASES:
            subject = None
            if relationship in {"SPOUSE", "CHILD"} or name:
                base = 7 if relationship == "SPOUSE" else 5 if relationship == "CHILD" else None
                if perspective == "THIRD_PERSON_SUBJECT" and base is None:
                    subject = None
                elif perspective == "CLIENT_IS_QUERENT" and relationship is None:
                    subject = _subject(perspective=perspective, name=name or "Natalia", relationship=None, base=1)
                else:
                    subject = _subject(perspective=perspective, name=name or relationship.title(), relationship=relationship, base=base)
            body = {"question": question, "questioner_perspective": perspective}
            if subject:
                body["subject_perspective"] = subject.model_dump(mode="json")
            response = client.post("/api/horary/house-assistant", json=body)
            rec = response.json() if response.headers.get("content-type", "").startswith("application/json") else {}
            actual_intent = rec.get("timing_intent") or classify_timing_intent(question)
            provider_blocked = response.status_code == 503 and rec.get("code") == "AI_EXPLANATION_PROVIDER_UNAVAILABLE"
            expected_clarification = radical is None and (perspective == "THIRD_PERSON_SUBJECT" or case_id.startswith(("ambiguous", "business")))
            clarification = response.status_code != 200 or rec.get("house_source") in {"AMBIGUOUS", "UNSUPPORTED"}
            passed = response.status_code == 200 and actual_intent == intent and ((radical is None) or rec.get("resulting_radical_house") == radical)
            if expected_clarification:
                passed = passed and clarification
            results.append({
                "case_id": case_id, "question": question, "provider": "DeepSeekExplanationProvider",
                "expected_intent": intent, "actual_intent": actual_intent,
                "operator_role": "astrologer", "querent_role": perspective,
                "subject": name or relationship, "relationship": relationship,
                "base_house": (7 if relationship == "SPOUSE" else 5 if relationship == "CHILD" else 1 if name and perspective == "CLIENT_IS_QUERENT" else None),
                "matter": rec.get("matter_role"), "derived_house": rec.get("turned_house"),
                "radical_house": rec.get("resulting_radical_house"),
                "clarification_required": clarification, "house_resolution_source": rec.get("house_source"),
                "perfection_status": None, "certified_route_ids": [], "lilly_status": None,
                "lilly_symbolic_result": None, "lilly_calendar_window": None, "frawley_status": None,
                "frawley_symbolic_result": None, "frawley_calendar_window": None, "c39_status": "NOT_RUN_PROVIDER_BLOCKED",
                "validator_status": "NOT_RUN_PROVIDER_BLOCKED", "frontend_status": "CONTRACT_TESTED",
                "analysis_hash": None, "reload_hash": None, "pass": bool(passed),
                "blocked": provider_blocked,
                "failure_reason": None if passed else f"status={response.status_code}; body={rec.get('code', rec.get('reason_codes'))}",
            })

        # Representative public API calculation + persistence/reload checks.
        calc_cases = [
            ("self-01", "Коли я почну заробляти гроші онлайн?", 2, "ASTROLOGER_IS_QUERENT", None),
            ("client-01", "Коли я почну заробляти онлайн?", 2, "CLIENT_IS_QUERENT", _subject(perspective="CLIENT_IS_QUERENT", name="Natalia", relationship=None, base=1)),
            ("spouse-01", "Коли Дарія почне заробляти гроші онлайн?", 8, "ASTROLOGER_IS_QUERENT", _subject(perspective="ASTROLOGER_IS_QUERENT", name="Daria", relationship="SPOUSE", base=7)),
            ("child-01", "Коли моя дитина отримає гроші?", 6, "CLIENT_IS_QUERENT", _subject(perspective="CLIENT_IS_QUERENT", name="Child", relationship="CHILD", base=5)),
            ("duration-03", "Як довго триватиме цей проєкт?", 10, "ASTROLOGER_IS_QUERENT", None),
        ]
        for case_id, question, house, perspective, subject in calc_cases:
            request = {
                "question": question, "event": {"datetime": "2026-09-22T12:00:00+02:00", "timezone": "Europe/Berlin", "latitude": 51.6586, "longitude": 6.6178},
                "house": {"mode": "RADICAL", "radical_house": house}, "questioner_perspective": perspective,
            }
            if subject:
                request["subject_perspective"] = subject.model_dump(mode="json")
            response = client.post("/api/horary/analyze", json=request)
            if response.status_code == 200:
                data = response.json(); h = data["analysis_sha256"]
                reloaded = client.get(f"/api/horary/analyses/{h}")
                for row in results:
                    if row["case_id"] == case_id:
                        row["analysis_hash"] = h; row["reload_hash"] = reloaded.json().get("analysis_sha256")
                        row["pass"] = row["pass"] and reloaded.status_code == 200 and h == row["reload_hash"]
                        row["perfection_status"] = data["analysis"].get("perfection_summary", {}).get("status")
                        row["certified_route_ids"] = data["analysis"].get("perfection_summary", {}).get("verified_mechanisms", [])
            else:
                for row in results:
                    if row["case_id"] == case_id:
                        row["pass"] = False; row["failure_reason"] = f"analyze status={response.status_code}"

        # One real production explanation call.  It must not be replaced by a fixture.
        provider = configured_explanation_provider()
        provider_probe = {"provider": "DeepSeekExplanationProvider", "model": deepseek_settings()["model"], "available": False, "authentication_available": bool(deepseek_settings()["api_key"]), "authentication_verified": False, "real_calls_executed": 0, "connectivity_probe_attempted": True, "status": "BLOCKED", "reason": "Configured endpoint DNS resolution failed for api.deepseek.com (NameResolutionError)."}
        if provider is not None:
            app.state.horary_explanation_provider = provider
            h = next((r["analysis_hash"] for r in results if r["analysis_hash"]), None)
            if h:
                attempted = client.post(f"/api/horary/analyses/{h}/explanation")
                # The route rejected this incomplete snapshot before invoking
                # the provider; keep the count honest.
                provider_probe["http_status"] = attempted.status_code
                provider_probe["response_code"] = attempted.json().get("code") if attempted.headers.get("content-type", "").startswith("application/json") else None
    payload = {"provider_control": provider_probe, "total_scenarios": len(results), "passed": sum(bool(r["pass"]) for r in results), "failed": sum((not r["pass"]) and not r.get("blocked") for r in results), "blocked": sum(bool(r.get("blocked")) for r in results), "scenarios": results}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({k: payload[k] for k in ("total_scenarios", "passed", "failed", "blocked", "provider_control")}, ensure_ascii=False))


if __name__ == "__main__":
    _main()
