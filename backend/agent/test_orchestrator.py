from agent import orchestrator


def test_pipeline_retries_invalid_test_artifact(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    attempts = {"tests": 0}

    class FakeArchitect:
        def build_plan(self, idea: str, improve_mode: bool = False, learning_context: str = "") -> dict:
            return {
                "project_name": "demo",
                "description": idea,
                "tech_stack": ["Python"],
                "phases": [{"name": "build", "tasks": ["code"]}],
                "files": [{"path": "main.py", "description": "main", "language": "Python"}],
            }

    class FakeCoder:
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
        def review(self, code: str, learning_context: str = "") -> dict:
            return {"has_errors": False, "errors": [], "issues": [], "summary": "ok", "score": 9}

        def improve_plan(self, *, idea: str, existing_plan: dict, review: dict, quality_gate: dict | None = None) -> dict:
            return existing_plan

    class FakeDevOps:
        def build_tests(self, code: str, filename: str) -> dict:
            attempts["tests"] += 1
            if attempts["tests"] == 1:
                return {"path": "test_main.py", "content": "", "type": "test"}
            return {"path": "test_pages/index.tsx", "content": "export default function test() { return true; }\n", "type": "test"}

        def build_cicd(self, project_type: str, files: list[str]) -> dict:
            return {"path": ".github/workflows/main.yml", "content": "name: CI\non: [push]\njobs:\n  test:\n    runs-on: ubuntu-latest\n    steps:\n      - run: echo ok\n", "type": "cicd"}

        def build_dockerfile(self, project_type: str, files: list[str]) -> dict:
            return {"path": "Dockerfile", "content": "FROM python:3.11-slim\nCMD [\"python\", \"main.py\"]\n", "type": "deploy"}

    monkeypatch.setattr(orchestrator, "ArchitectAgent", FakeArchitect)
    monkeypatch.setattr(orchestrator, "CoderAgent", FakeCoder)
    monkeypatch.setattr(orchestrator, "ReviewerAgent", FakeReviewer)
    monkeypatch.setattr(orchestrator, "DevOpsAgent", FakeDevOps)

    result = orchestrator.run_pipeline("Build a sample app")
    assert "main.py" in result["all_code"]
    assert "test_pages/index.tsx" in result["all_code"]
    assert (tmp_path / "output" / "test_pages" / "index.tsx").exists()
    assert attempts["tests"] == 2
    assert result["artifact_validation"] == []
