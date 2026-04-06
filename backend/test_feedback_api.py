from pathlib import Path

from fastapi.testclient import TestClient

from api import app


client = TestClient(app)


def test_feedback_endpoint_persists_rating_and_returns_success(monkeypatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("RLHF_AUTO_TRAIN", "false")

    payload = {
        "idea": "Build a todo app",
        "code": "print('hello')",
        "rating": 5,
        "provider": "autogenesis",
        "generated_files": ["main.py"],
    }
    response = client.post("/feedback", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["feedback_id"] == 1
    assert data["scheduled_training"] is False

    feedback_file = tmp_path / "storage" / "feedback.json"
    assert feedback_file.exists()
    assert "todo app" in feedback_file.read_text(encoding="utf-8")


def test_feedback_stats_endpoint_returns_expected_keys(monkeypatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)
    stats_response = client.get("/feedback/stats")
    assert stats_response.status_code == 200
    stats = stats_response.json()
    assert "feedback_count" in stats
    assert "adapter_version" in stats
    assert "training_runs" in stats


def test_feedback_endpoint_can_schedule_training(monkeypatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("RLHF_AUTO_TRAIN", "true")
    monkeypatch.setenv("RLHF_MIN_FEEDBACK_FOR_TRAIN", "1")
    called = {"value": False}

    def fake_train(min_feedback_for_train: int = 10):
        called["value"] = True
        return {"status": "ok"}

    monkeypatch.setattr("agent.feedback.run_training_cycle", fake_train)
    payload = {
        "idea": "Build weather app",
        "code": "print('ok')",
        "rating": 4,
        "provider": "autogenesis",
        "generated_files": ["main.py"],
        "auto_train": True,
    }
    response = client.post("/feedback", json=payload)
    assert response.status_code == 200
    assert response.json()["scheduled_training"] is True
    assert called["value"] is True
