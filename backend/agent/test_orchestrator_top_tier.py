from agent import orchestrator


def _install_fake_agents(monkeypatch):
    class FakeArchitect:
        def __init__(self, provider: str | None = None):
            self.provider = provider or "gemini"

        def build_plan(self, idea: str, improve_mode: bool = False, learning_context: str = "") -> dict:
            return {
                "project_name": "demo",
                "description": idea,
                "tech_stack": ["Python"],
                "phases": [{"name": "build", "tasks": ["code"]}],
                "files": [{"path": "main.py", "description": "main", "language": "Python"}],
            }

    class FakeCoder:
        def __init__(self, provider: str | None = None):
            self.provider = provider or "groq"

        def build_file(
            self,
            idea: str,
            file_path: str,
            file_desc: str,
            file_lang: str,
            other_files: list[str],
            improve_mode: bool = False,
            learning_context: str = "",
        ) -> str:
            return "def main() -> None:\n    print('ok')\n"

    class FakeReviewer:
        def __init__(self, provider: str | None = None):
            self.provider = provider or "gemini"

        def review(self, code: str, learning_context: str = "") -> dict:
            return {"score": 0.9, "issues": [], "errors": [], "summary": "ok"}

        def improve_plan(self, *, idea: str, existing_plan: dict, review: dict, quality_gate: dict | None = None) -> dict:
            return existing_plan

    class FakeDevOps:
        def __init__(self, provider: str | None = None):
            self.provider = provider or "groq"

        def build_tests(self, code: str, filename: str) -> dict:
            return {"path": "test_main.py", "content": "def test_main():\n    assert True\n", "type": "test"}

        def build_cicd(self, project_type: str, files: list[str]) -> dict:
            return {"path": ".github/workflows/main.yml", "content": "name: CI\non: [push]\n", "type": "cicd"}

        def build_dockerfile(self, project_type: str, files: list[str]) -> dict:
            return {"path": "Dockerfile", "content": "FROM python:3.11-slim\nCMD [\"python\", \"main.py\"]\n", "type": "deploy"}

    monkeypatch.setattr(orchestrator, "ArchitectAgent", FakeArchitect)
    monkeypatch.setattr(orchestrator, "CoderAgent", FakeCoder)
    monkeypatch.setattr(orchestrator, "ReviewerAgent", FakeReviewer)
    monkeypatch.setattr(orchestrator, "DevOpsAgent", FakeDevOps)


def test_top_tier_retries_until_quality_gate_passes(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TOP_TIER_MODE", "true")
    monkeypatch.setenv("TOP_TIER_MAX_ATTEMPTS", "3")
    _install_fake_agents(monkeypatch)

    calls = {"count": 0}

    def fake_quality_gate(**kwargs):
        calls["count"] += 1
        passed = calls["count"] >= 2
        return {
            "quality_score": 0.9 if passed else 0.4,
            "threshold": 0.85,
            "passed": passed,
            "failure_reasons": [] if passed else ["quality score 0.40 below threshold 0.85"],
            "checks": {},
        }

    monkeypatch.setattr(orchestrator, "evaluate_quality_gate", fake_quality_gate)

    result = orchestrator.run_pipeline("Build a sample app")
    assert result["success"] is True
    assert result["failed"] is False
    assert result["total_attempts"] == 2
    assert len(result["attempts"]) == 2
    assert calls["count"] == 2


def test_top_tier_returns_structured_failure_after_max_attempts(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TOP_TIER_MODE", "true")
    monkeypatch.setenv("TOP_TIER_MAX_ATTEMPTS", "2")
    _install_fake_agents(monkeypatch)

    def fake_quality_gate(**kwargs):
        return {
            "quality_score": 0.2,
            "threshold": 0.85,
            "passed": False,
            "failure_reasons": ["quality score 0.20 below threshold 0.85"],
            "checks": {},
        }

    monkeypatch.setattr(orchestrator, "evaluate_quality_gate", fake_quality_gate)

    result = orchestrator.run_pipeline("Build a sample app")
    assert result["success"] is False
    assert result["failed"] is True
    assert result["total_attempts"] == 2
    assert "quality gate failed" in result["deploy"]["message"].lower()
