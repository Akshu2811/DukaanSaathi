from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def test_health_ok_after_migrations(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["app"] == "DukaanSaathi"
    assert body["database"]["ok"] is True
    assert body["database"]["revision"] is not None
    assert body["database"]["revision"] == body["database"]["head_revision"]
    assert body["database"]["migrations_current"] is True


def test_health_degraded_when_migrations_not_applied(settings: Settings) -> None:
    with TestClient(create_app(settings)) as unmigrated:
        response = unmigrated.get("/api/health")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "degraded"
    assert body["database"]["ok"] is True
    assert body["database"]["revision"] is None
    assert body["database"]["migrations_current"] is False


def test_capabilities_without_api_keys(client: TestClient) -> None:
    body = client.get("/api/capabilities").json()
    assert [lang["code"] for lang in body["languages"]] == ["te", "hi", "en"]
    assert [lang["bcp47"] for lang in body["languages"]] == ["te-IN", "hi-IN", "en-IN"]
    assert body["typed_input"] is True
    assert body["default_language"] == "en"
    assert {p["kind"]: p["active"] for p in body["providers"]} == {
        "stt": "mock",
        "tts": "mock",
        "llm": "mock",
    }
    assert all(p["available"] is False for p in body["providers"])


def test_cors_allows_frontend_origin(client: TestClient) -> None:
    response = client.options(
        "/api/health",
        headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"},
    )
    assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"
