from fastapi.testclient import TestClient

import api as api_module


client = TestClient(api_module.app)


def test_preview_status_endpoint_returns_payload(monkeypatch):
    monkeypatch.setattr(
        "agent.preview.get_preview_status",
        lambda: {"running": False, "project_type": "static", "message": "ok"},
    )
    response = client.get("/preview/status")
    assert response.status_code == 200
    payload = response.json()
    assert payload["project_type"] == "static"


def test_preview_start_uses_preview_module(monkeypatch, tmp_path):
    output_dir = tmp_path / "output"
    output_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        "agent.preview.start_preview",
        lambda project_path: {"success": True, "status": "running", "project_path": project_path},
    )

    response = client.post("/preview/start", json={"project_path": "output"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["success"] is True
    assert payload["status"] == "running"
