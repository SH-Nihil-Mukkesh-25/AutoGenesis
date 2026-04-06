from agent import planner
import pytest


def test_generate_plan_uses_agent_result_when_shape_is_valid(monkeypatch):
    def fake_run_agent(prompt: str, mode: str = "plan", preferred_provider: str | None = None):
        return {
            "project_name": "demo",
            "description": "demo",
            "tech_stack": ["Python"],
            "phases": [{"name": "Phase 1", "tasks": ["task"]}],
            "files": [{"path": "main.py", "description": "Main", "language": "Python"}],
        }

    monkeypatch.setattr(planner, "run_agent", fake_run_agent)
    result = planner.generate_plan("Build api")
    assert result["project_name"] == "demo"
    assert result["files"][0]["path"] == "main.py"


def test_generate_plan_raises_when_agent_payload_is_invalid_and_fallback_disabled(monkeypatch):
    monkeypatch.delenv("ALLOW_TEMPLATE_FALLBACK", raising=False)
    monkeypatch.setattr(planner, "run_agent", lambda *args, **kwargs: {"response": "not-json"})
    with pytest.raises(Exception):
        planner.generate_plan("Build website")


def test_generate_plan_can_fallback_when_explicitly_enabled(monkeypatch):
    monkeypatch.setenv("ALLOW_TEMPLATE_FALLBACK", "true")
    monkeypatch.setattr(planner, "run_agent", lambda *args, **kwargs: {"response": "not-json"})
    result = planner.generate_plan("Build website")
    assert "files" in result
    assert len(result["files"]) > 0
