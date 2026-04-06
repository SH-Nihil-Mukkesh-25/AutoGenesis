import json

from fastapi.testclient import TestClient

import api as api_module


client = TestClient(api_module.app)


def test_run_endpoint_returns_orchestrator_result(monkeypatch):
    def fake_run_pipeline(idea: str, auto_deploy: bool = False, improve_mode: bool = False):
        return {"idea": idea, "code_files": ["main.py"], "review": {"errors": []}}

    monkeypatch.setattr(api_module, "run_pipeline", fake_run_pipeline)
    response = client.post("/run", json={"idea": "Build calculator", "improve": False})
    assert response.status_code == 200
    payload = response.json()
    assert payload["result"]["idea"] == "Build calculator"
    assert payload["result"]["code_files"] == ["main.py"]


def test_run_stream_endpoint_emits_sse(monkeypatch):
    def fake_stream(idea: str, auto_deploy: bool = False, improve_mode: bool = False):
        yield json.dumps({"step": "start", "percent": 1, "message": "starting", "data": {}})
        yield json.dumps({"step": "complete", "percent": 100, "message": "done", "data": {"idea": idea}})

    monkeypatch.setattr(api_module, "run_pipeline_streaming", fake_stream)
    response = client.post("/run-stream", json={"idea": "Build api", "improve": False})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert 'data: {"step": "start"' in response.text
    assert '"step": "complete"' in response.text


def test_run_endpoint_rejects_empty_idea():
    response = client.post("/run", json={"idea": "   ", "improve": False})
    assert response.status_code == 400
    assert "must not be empty" in response.json()["detail"]


def test_run_stream_emits_error_event_on_pipeline_failure(monkeypatch):
    def fake_stream(_idea: str, auto_deploy: bool = False, improve_mode: bool = False):
        yield json.dumps({"step": "start", "percent": 1, "message": "starting", "data": {}})
        raise RuntimeError("stream crashed")

    monkeypatch.setattr(api_module, "run_pipeline_streaming", fake_stream)
    response = client.post("/run-stream", json={"idea": "Build api", "improve": False})
    assert response.status_code == 200
    assert '"step": "error"' in response.text
    assert "stream crashed" in response.text
