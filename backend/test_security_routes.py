from pathlib import Path

from fastapi.testclient import TestClient

from api import app


client = TestClient(app)


def test_debug_endpoint_is_removed():
    response = client.get("/debug")
    assert response.status_code == 404


def test_reset_disabled_without_admin_token_env():
    response = client.delete("/reset")
    assert response.status_code == 503
    assert "disabled" in response.json()["detail"].lower()


def test_reset_requires_valid_admin_header(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("ADMIN_RESET_TOKEN", "secret-token")
    monkeypatch.chdir(tmp_path)

    storage = tmp_path / "storage"
    storage.mkdir(parents=True, exist_ok=True)
    (storage / "memory.json").write_text("[]", encoding="utf-8")
    (storage / "intelligence.json").write_text("{}", encoding="utf-8")
    (storage / "feedback.json").write_text("[]", encoding="utf-8")
    (storage / "rlhf_meta.json").write_text("{}", encoding="utf-8")
    output = tmp_path / "output"
    output.mkdir(parents=True, exist_ok=True)
    (output / "dummy.txt").write_text("x", encoding="utf-8")

    unauthorized = client.delete("/reset")
    assert unauthorized.status_code == 401

    authorized = client.delete("/reset", headers={"x-admin-token": "secret-token"})
    assert authorized.status_code == 200
    payload = authorized.json()
    assert payload["success"] is True
    assert "storage/memory.json" in payload["deleted"]
    assert "storage/intelligence.json" in payload["deleted"]
    assert "storage/feedback.json" in payload["deleted"]
    assert "storage/rlhf_meta.json" in payload["deleted"]
    assert "output/" in payload["deleted"]


def test_security_headers_present():
    response = client.get("/ping")
    assert response.status_code == 200
    assert response.headers.get("x-content-type-options") == "nosniff"
    assert response.headers.get("x-frame-options") == "DENY"


def test_cors_allows_configured_origin():
    response = client.get("/ping", headers={"Origin": "http://localhost:3000"})
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "http://localhost:3000"
