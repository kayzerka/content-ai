import asyncio
import base64
from contextlib import asynccontextmanager, closing
import sqlite3
import sys

from fastapi import FastAPI
from fastapi.testclient import TestClient
import httpx
import pytest
from datetime import datetime, timezone

from routes.horary_api import router, start_horary, stop_horary
import routes.horary_api as horary_api_module
from services.horary.access import password_hash
from services.horary.config import HorarySettings
from services.horary.models import IntegrationError, UnexpectedEngineFailure
from services.horary.repository import PersistenceFailure
from services.horary.worker import WorkerFailure




_TEST_OPERATOR = "operator"
_TEST_PASSWORD = "correct horse battery staple"
_TEST_ORIGIN = "http://localhost"


def _basic(user=_TEST_OPERATOR, password=_TEST_PASSWORD):
    token = base64.b64encode(f"{user}:{password}".encode()).decode()
    return f"Basic {token}"


def _operator_headers():
    return {
        "Authorization": _basic(),
        "X-Horary-Request": "1",
        "Origin": _TEST_ORIGIN,
    }


@pytest.fixture(autouse=True)
def _configured_operator_access(monkeypatch):
    monkeypatch.setenv("HORARY_OPERATOR_USERNAME", _TEST_OPERATOR)
    monkeypatch.setenv(
        "HORARY_OPERATOR_PASSWORD_HASH",
        password_hash(_TEST_PASSWORD),
    )
    monkeypatch.setenv("HORARY_OPERATOR_ORIGIN", _TEST_ORIGIN)


@pytest.fixture
def api(tmp_path):
    settings = HorarySettings(tmp_path / "horary.sqlite")

    @asynccontextmanager
    async def lifespan(app):
        await start_horary(app, settings)
        try:
            yield
        finally:
            await stop_horary(app)

    app = FastAPI(lifespan=lifespan)
    app.include_router(router)

    with TestClient(
        app,
        base_url=_TEST_ORIGIN,
        headers=_operator_headers(),
    ) as client:
        yield client, app

    assert app.state.horary_worker is None


def count_rows(app):
    with closing(sqlite3.connect(app.state.horary_repository.path)) as con:
        return con.execute("SELECT COUNT(*) FROM horary_analyses").fetchone()[0]


def test_real_post_persisted_before_response_and_identical_get(api, horary_request, horary_completed):
    client, app = api
    response = client.post("/api/horary/analyze", json=horary_request.model_dump(mode="json"))
    assert response.status_code == 200, response.text
    data = response.json()
    expected = horary_completed.model_dump(mode="json")

    # Two independent current recalculations may have different authority
    # timestamps. The canonical analysis/hash and authority provenance must
    # remain identical.
    assert data["status"] == expected["status"]
    assert data["analysis"] == expected["analysis"]
    assert data["analysis_sha256"] == expected["analysis_sha256"]

    assert data["analysis_authority"]["type"] == "CURRENT_RECALCULATION"
    assert expected["analysis_authority"]["type"] == "CURRENT_RECALCULATION"

    assert (
        data["analysis_authority"]["analysis_sha256"]
        == expected["analysis_authority"]["analysis_sha256"]
        == data["analysis_sha256"]
    )
    assert (
        data["analysis_authority"]["engine"]
        == expected["analysis_authority"]["engine"]
        == data["analysis"]["engine"]
    )
    assert data["analysis_authority"]["timestamp_basis"] == "CALCULATION_COMPLETED_AT"
    assert expected["analysis_authority"]["timestamp_basis"] == "CALCULATION_COMPLETED_AT"

    assert count_rows(app) == 1
    stored = app.state.horary_repository.get(data["analysis_sha256"])
    stored_json = stored.model_dump(mode="json")
    assert stored_json["analysis"] == data["analysis"]
    assert stored_json["analysis_sha256"] == data["analysis_sha256"]
    assert stored_json["analysis_authority"]["type"] == "SAVED_ANALYSIS_SNAPSHOT"
    assert stored_json["analysis_authority"]["analysis_sha256"] == data["analysis_sha256"]
    assert stored_json["analysis_authority"]["engine"] == data["analysis"]["engine"]

    retrieved = client.get("/api/horary/analyses/" + data["analysis_sha256"])
    assert retrieved.status_code == 200
    assert retrieved.json() == stored_json
    assert data["analysis"]["final_judgment"] is None
    assert data["analysis"]["outcome_timing"] is None
    assert "created_at" not in data["analysis"]


def test_timing_evidence_endpoint_is_read_only_and_non_predictive(api, horary_request):
    client, _ = api
    response = client.post("/api/horary/analyze", json=horary_request.model_dump(mode="json"))
    assert response.status_code == 200, response.text
    analysis_hash = response.json()["analysis_sha256"]
    evidence = client.get(f"/api/horary/analyses/{analysis_hash}/timing-evidence")
    assert evidence.status_code == 200, evidence.text
    body = evidence.json()
    assert body["analysis_sha256"] == analysis_hash
    assert "evidence_sha256" in body
    assert "predicted_datetime" not in body
    assert "symbolic_unit" not in body
    assert body["routes"] == [] or isinstance(body["routes"], list)


def test_timing_evidence_unknown_hash(api):
    client, _ = api
    response = client.get("/api/horary/analyses/" + "0" * 64 + "/timing-evidence")
    assert response.status_code == 404
    assert response.json()["code"] == "HORAR_ANALYSIS_NOT_FOUND"


@pytest.mark.parametrize("house,expected_mechanisms", [(1, ()), (3, ())])
def test_real_non_direct_state_is_completed_and_persisted(api, horary_request, house, expected_mechanisms):
    client, app = api
    data = horary_request.model_dump(mode="json")
    data["house"]["radical_house"] = house
    response = client.post("/api/horary/analyze", json=data)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "COMPLETED_ANALYSIS"
    assert body["analysis"]["perfection_summary"]["verified_mechanisms"] == list(expected_mechanisms)
    assert count_rows(app) == 1


def test_unknown_hash(api):
    client, _ = api
    response = client.get("/api/horary/analyses/" + "0" * 64)
    assert response.status_code == 404
    assert response.json()["code"] == "HORAR_ANALYSIS_NOT_FOUND"


@pytest.mark.parametrize("value", ["a" * 63, "a" * 65, "A" * 64, "z" * 64])
def test_malformed_hash(api, value):
    response = api[0].get("/api/horary/analyses/" + value)
    assert response.status_code == 422
    assert response.json()["code"] == "REQUEST_VALIDATION_ERROR"


def test_saved_case_detail_history_and_outcome_preserve_prediction(api, horary_request):
    client, _ = api
    data = horary_request.model_dump(mode="json")
    data.update({
        "client_name": "Наталья Авенкова", "client_city": "Київ", "client_country": "Україна",
        "question_understood_at": data["event"]["datetime"],
        "trigger_event_at": "2026-09-21T10:00:00+03:00",
        "horizon_mode": "RELATIVE", "horizon_amount": 3, "horizon_unit": "HOUR",
    })
    saved = client.post("/api/horary/cases/calculate", json=data)
    assert saved.status_code == 200, saved.text
    body = saved.json()
    case_id, prediction_id = body["case_id"], body["prediction_id"]
    detail = client.get(f"/api/horary/cases/{case_id}").json()
    snapshot = detail["predictions"][0]["snapshot_json"]
    assert detail["case"]["chart_datetime"] == data["question_understood_at"]
    assert client.get(f"/api/horary/clients/{detail['case']['client_id']}/history").status_code == 200
    outcome = client.post(f"/api/horary/cases/{case_id}/outcome", json={
        "prediction_id": prediction_id, "monitor_status": "FULFILLED",
        "actual_event_at": "2026-09-22T15:00:00+02:00", "notes": "confirmed",
    })
    assert outcome.status_code == 200
    assert client.get(f"/api/horary/cases/{case_id}").json()["predictions"][0]["snapshot_json"] == snapshot


def test_saved_case_delete_removes_case_and_owned_records_but_not_other_case(api, horary_request):
    client, _ = api
    data = horary_request.model_dump(mode="json")
    data.update({"client_name": "Delete Me", "client_city": "Wesel", "client_country": "Germany",
                 "question_understood_at": data["event"]["datetime"]})
    first = client.post("/api/horary/cases/calculate", json=data)
    assert first.status_code == 200, first.text
    case_id = first.json()["case_id"]
    second_data = {**data, "question": "another saved question"}
    second = client.post("/api/horary/cases/calculate", json=second_data)
    assert second.status_code == 200, second.text
    deleted = client.delete(f"/api/horary/cases/{case_id}")
    assert deleted.status_code == 200
    assert deleted.json() == {"status": "DELETED", "case_id": case_id}
    assert client.get(f"/api/horary/cases/{case_id}").status_code == 404
    listed = client.get("/api/horary/cases", params={"q": "Delete Me"}).json()["cases"]
    assert all(item["id"] != case_id for item in listed)
    assert any(item["id"] == second.json()["case_id"] for item in listed)
    assert client.delete(f"/api/horary/cases/{case_id}").status_code == 404


def test_server_now_is_one_authoritative_chart_instant(api, horary_request, monkeypatch):
    client, _ = api
    captured = datetime(2026, 9, 24, 19, 43, 27, 123456, tzinfo=timezone.utc)
    monkeypatch.setattr(horary_api_module, "_server_now", lambda: captured)
    data = horary_request.model_dump(mode="json")
    data.update({
        "client_name": "Live Now", "client_city": "Wesel", "client_country": "Germany",
        "question_understood_at": None, "chart_time_source": "SERVER_NOW",
        # Deliberately provide a different valid browser-side moment; the server must replace it.
        "event": {**data["event"], "datetime": "2026-09-24T10:00:00+00:00", "timezone": "UTC"},
    })
    response = client.post("/api/horary/cases/calculate", json=data)
    assert response.status_code == 200, response.text
    body = response.json()
    expected = captured.isoformat()
    assert body["analysis"]["analysis"]["event"]["utc_datetime"] == captured.astimezone(timezone.utc).isoformat()
    detail = client.get(f"/api/horary/cases/{body['case_id']}").json()
    assert detail["case"]["question_understood_at"] == expected
    assert detail["case"]["chart_datetime"] == expected
    assert detail["case"]["chart_time_source"] == "SERVER_NOW"
    assert captured.astimezone(timezone.utc).isoformat() in detail["predictions"][0]["snapshot_json"]


def test_location_resolution_endpoint_returns_provider_candidates(api):
    client, app = api

    class Candidate:
        def as_dict(self):
            return {
                "display_name": "Wesel, Germany", "city": "Wesel",
                "region": "Nordrhein-Westfalen", "country": "Germany",
                "latitude": 51.657, "longitude": 6.62, "timezone": "Europe/Berlin",
            }

    class Resolver:
        def resolve(self, country, place):
            assert (country, place) == ("Germany", "Wesel")
            return [Candidate()]

    app.state.location_resolver = Resolver()
    response = client.post("/api/horary/locations/resolve", json={"country": "Germany", "place": "Wesel"})
    assert response.status_code == 200
    assert response.json()["candidates"][0]["timezone"] == "Europe/Berlin"


def test_validation_is_distinct_and_sanitized(api, horary_request):
    client, app = api
    data = horary_request.model_dump(mode="json")
    data["event"]["timezone"] = "/private/secret/path"
    data["house"]["radical_house"] = True
    response = client.post("/api/horary/analyze", json=data)
    assert response.status_code == 422
    assert response.json()["code"] == "REQUEST_VALIDATION_ERROR"
    assert "/private/" not in response.text
    assert count_rows(app) == 0
    malformed = client.post("/api/horary/analyze", content="{broken", headers={"Content-Type": "application/json"})
    assert malformed.status_code == 422
    assert malformed.json()["code"] == "REQUEST_VALIDATION_ERROR"


@pytest.mark.parametrize("kind", ["worker", "adapter"])
def test_unexpected_failures_are_sanitized(api, horary_request, monkeypatch, kind):
    client, app = api
    async def fail(_):
        if kind == "worker":
            raise WorkerFailure("Traceback /private/secret/path SECRET_TOKEN=123")
        return UnexpectedEngineFailure(error=IntegrationError(
            code="HORAR_UNEXPECTED_ENGINE_FAILURE", stage="chart", exception_type="ValueError",
            message="Traceback /private/secret/path SECRET_TOKEN=123",
        ))
    monkeypatch.setattr(app.state.horary_worker, "execute", fail)
    response = client.post("/api/horary/analyze", json=horary_request.model_dump(mode="json"))
    assert response.status_code == 500
    assert response.json()["code"] == "HORAR_UNEXPECTED_ENGINE_FAILURE"
    for forbidden in ("Traceback", "/private/", "SECRET_TOKEN", "ValueError"):
        assert forbidden not in response.text
    assert count_rows(app) == 0


def test_persistence_failure_prevents_success(api, horary_request, horary_completed, monkeypatch):
    client, app = api
    async def complete(_):
        return horary_completed
    def fail(*args):
        raise PersistenceFailure("Traceback /private/secret/database.sqlite")
    monkeypatch.setattr(app.state.horary_worker, "execute", complete)
    monkeypatch.setattr(app.state.horary_repository, "save", fail)
    response = client.post("/api/horary/analyze", json=horary_request.model_dump(mode="json"))
    assert response.status_code == 500
    assert response.json()["code"] == "HORAR_PERSISTENCE_FAILURE"
    assert "Traceback" not in response.text and "/private/" not in response.text
    assert count_rows(app) == 0


def test_corrupted_record_is_never_returned(api, horary_request, horary_completed):
    client, app = api
    repo = app.state.horary_repository
    repo.save(horary_request, horary_completed)
    with closing(sqlite3.connect(repo.path)) as con, con:
        con.execute("DROP TRIGGER horary_analyses_no_update")
        con.execute("UPDATE horary_analyses SET analysis_json = ?", ('{"question":"/private/secret"}',))
    response = client.get("/api/horary/analyses/" + horary_completed.analysis_sha256)
    assert response.status_code == 500
    assert response.json()["code"] == "HORAR_STORED_ANALYSIS_INTEGRITY_FAILURE"
    assert "analysis" not in response.json()
    assert "/private/" not in response.text


def test_real_worker_capacity_maps_to_503(tmp_path, horary_request):
    async def run():
        app = FastAPI()
        app.include_router(router)
        await start_horary(app, HorarySettings(tmp_path / "db"))
        worker = app.state.horary_worker
        worker._command = (sys.executable, "-B", "-c", "import time; time.sleep(30)")
        try:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=_TEST_ORIGIN, headers=_operator_headers()) as client:
                pending = asyncio.create_task(client.post("/api/horary/analyze", json=horary_request.model_dump(mode="json")))
                async with asyncio.timeout(5):
                    while not worker.process_ids:
                        await asyncio.sleep(0.01)
                response = await client.post("/api/horary/analyze", json=horary_request.model_dump(mode="json"))
                assert response.status_code == 503
                assert response.json()["code"] == "HORAR_CAPACITY_EXHAUSTED"
                assert count_rows(app) == 0
                pending.cancel()
                await asyncio.gather(pending, return_exceptions=True)
                assert worker.active_count == 0 and not worker.process_ids
        finally:
            await stop_horary(app)
    asyncio.run(run())


def test_real_worker_timeout_maps_to_504(api, horary_request):
    client, app = api
    worker = app.state.horary_worker
    worker.timeout = 0.4
    worker._command = (sys.executable, "-B", "-c", "import time; time.sleep(30)")
    response = client.post("/api/horary/analyze", json=horary_request.model_dump(mode="json"))
    assert response.status_code == 504
    assert response.json()["code"] == "HORAR_CALCULATION_TIMEOUT"
    assert not worker.process_ids and worker.active_count == 0
    assert count_rows(app) == 0


def test_unconfigured_service_disabled_and_no_full_app_import(monkeypatch, horary_request):
    monkeypatch.delenv("HORARY_DB_PATH", raising=False)
    app = FastAPI()
    app.include_router(router)
    asyncio.run(start_horary(app))
    with TestClient(app, base_url=_TEST_ORIGIN, headers=_operator_headers()) as client:
        response = client.post("/api/horary/analyze", json=horary_request.model_dump(mode="json"))
        assert response.status_code == 503
        assert response.json()["code"] == "HORAR_SERVICE_UNAVAILABLE"
    assert "app" not in sys.modules and "server.app" not in sys.modules
