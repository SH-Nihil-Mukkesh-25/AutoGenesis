from fastapi.testclient import TestClient

import api as api_module


client = TestClient(api_module.app)


def test_kestra_summarize_returns_503_when_disabled(monkeypatch):
    monkeypatch.setattr(
        "agent.kestra.trigger_memory_summary",
        lambda **kwargs: {"success": False, "status": "disabled", "message": "KESTRA_ENABLED is false"},
    )
    response = client.post("/kestra/summarize", json={"memory_path": "storage/memory.json", "reason": "manual"})
    assert response.status_code == 503


def test_kestra_summarize_returns_execution_id(monkeypatch):
    monkeypatch.setattr(
        "agent.kestra.trigger_memory_summary",
        lambda **kwargs: {"success": True, "status": "triggered", "execution_id": "exec-123"},
    )
    response = client.post("/kestra/summarize", json={"memory_path": "storage/memory.json", "reason": "manual"})
    assert response.status_code == 200
    assert response.json()["execution_id"] == "exec-123"


def test_kestra_status_returns_history(monkeypatch):
    monkeypatch.setattr(
        "agent.kestra.get_kestra_status",
        lambda: {"enabled": True, "api_url": "http://localhost:8080", "runs": [{"execution_id": "x"}]},
    )
    response = client.get("/kestra/status")
    assert response.status_code == 200
    payload = response.json()
    assert payload["enabled"] is True
    assert payload["runs"][0]["execution_id"] == "x"
