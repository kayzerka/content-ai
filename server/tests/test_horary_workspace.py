import base64
import hashlib
import os
import sys
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

SERVER = Path(__file__).resolve().parents[1]
if str(SERVER) not in sys.path:
    sys.path.insert(0, str(SERVER))

from routes.horary_workspace import router as workspace_router
from services.horary.access import OperatorAccess, configure_access, password_hash


def _basic(user: str, password: str) -> str:
    token = base64.b64encode(f"{user}:{password}".encode()).decode()
    return f"Basic {token}"


@pytest.fixture
def protected_app(monkeypatch):
    password = "correct horse battery staple"
    monkeypatch.setenv("HORARY_OPERATOR_USERNAME", "operator")
    monkeypatch.setenv("HORARY_OPERATOR_PASSWORD_HASH", password_hash(password))
    monkeypatch.setenv("HORARY_OPERATOR_ORIGIN", "http://localhost")
    app = FastAPI()
    configure_access(app)
    app.include_router(workspace_router)
    return app, password


def test_workspace_available_without_operator_access(monkeypatch):
    """Horary workspace is part of the local Content AI UI and needs no second login."""
    for name in (
        "HORARY_OPERATOR_USERNAME",
        "HORARY_OPERATOR_PASSWORD_HASH",
        "HORARY_OPERATOR_ORIGIN",
    ):
        monkeypatch.delenv(name, raising=False)

    app = FastAPI()
    configure_access(app)
    app.include_router(workspace_router)

    client = TestClient(app, base_url="http://localhost")
    response = client.get("/horary")

    assert response.status_code == 200
    assert "WWW-Authenticate" not in response.headers


def test_workspace_does_not_require_basic_auth(protected_app):
    """Configured legacy operator credentials must not make the workspace challenge."""
    app, password = protected_app
    client = TestClient(app, base_url="http://localhost")

    response = client.get("/horary")

    assert response.status_code == 200
    assert "WWW-Authenticate" not in response.headers


def test_navigation_probe_reports_workspace_available(protected_app):
    """Navigation availability no longer represents Basic Auth state."""
    app, password = protected_app
    client = TestClient(app, base_url="http://localhost")

    response = client.get("/horary/access")

    assert response.status_code == 200
    assert response.json() == {"authorized": True}
    assert "WWW-Authenticate" not in response.headers



def test_navigation_probe_never_challenges(protected_app):
    app, password = protected_app
    client = TestClient(app, base_url="http://localhost")
    response = client.get("/horary/access")

    assert response.status_code == 200
    assert response.json() == {"authorized": True}
    assert "WWW-Authenticate" not in response.headers
    allowed = client.get("/horary/access", headers={"Authorization": _basic("operator", password)})
    assert allowed.status_code == 200
    assert allowed.json() == {"authorized": True}


def test_access_configuration_rejects_insecure_remote_origin():
    with pytest.raises(ValueError, match="HTTPS"):
        OperatorAccess("operator", password_hash("correct horse battery staple"), "http://example.com")


def test_password_hash_is_salted_and_verifiable():
    password = "correct horse battery staple"
    first = password_hash(password)
    second = password_hash(password)
    assert first != second
    access = OperatorAccess("operator", first, "https://example.com")
    assert access.verify(_basic("operator", password))
    assert not access.verify(_basic("operator", "incorrect password value"))


def test_static_workspace_uses_text_only_renderer_contract():
    renderer = (SERVER / "static/js/horary-render.js").read_text(encoding="utf-8")
    app_js = (SERVER / "static/js/horary.js").read_text(encoding="utf-8")
    assert ".innerHTML" not in renderer
    assert ".innerHTML" not in app_js
    assert "textContent" in renderer
    assert "X-Horary-Request" in app_js
    assert "final_judgment" in renderer
    assert "outcome_timing" in renderer
    assert "Хронологія Місяця" in renderer
    assert "Наступний астрономічний контакт" in renderer
    assert "timing_system_results" in renderer
    assert "Вільям Ліллі" in renderer
    assert "Джон Фроулі" in renderer
    assert "Система Horar Engine" in renderer
    assert "Варіант" in renderer


def test_saved_case_workspace_markers_are_present():
    template = (SERVER / "templates/horary.html").read_text(encoding="utf-8")
    app_js = (SERVER / "static/js/horary.js").read_text(encoding="utf-8")
    for marker in ("Збережені хорарні розрахунки", "saved-monitor-filter", "case-detail", "saved-due", "saved-status", "chart-country", "chart-city", "resolve-location", "house-help-open", "house-help-panel", "Як правильно визначити дім", "Кверент", "Квезит", "Швидка шпаргалка домів", "Базовий дім", "Номер похідного дому", "криптобот"):
        assert marker in template
    assert template.count('id="house-help-panel"') == 1
    assert template.count('id="house-help-open"') == 1
    for marker in ("/api/horary/cases?${params}", "/api/horary/cases/", "/outcome", "/history", "/api/horary/locations/resolve"):
        assert marker in app_js
    assert "if (turned) byId('radical-house').value = '';" in app_js
    assert "event.key === 'Escape'" in app_js
    assert "event.target === byId('house-help-panel')" in app_js


def test_saved_case_delete_workspace_markers_are_safe():
    template = (SERVER / "templates/horary.html").read_text(encoding="utf-8")
    app_js = (SERVER / "static/js/horary.js").read_text(encoding="utf-8")
    assert template.count('id="delete-case-panel"') == 1
    for marker in ("Видалити", "Скасувати", "Видалити назавжди", "Цю дію неможливо скасувати", 'type="button"'):
        assert marker in template
    for marker in ("requestDeleteCase", "method:'DELETE'", "encodeURIComponent(pendingDeleteCase.id)", "deletingCase", "Розрахунок видалено.", "delete-case-panel", "delete-case-confirm"):
        assert marker in app_js
