from agent.orchestrator import _build_artifact_with_retry
from agent.validators import validate_dockerfile_content, validate_plan_schema, validate_yaml_content


def test_plan_schema_validation_rejects_empty_files():
    is_valid, reason = validate_plan_schema({"project_name": "x", "files": []})
    assert is_valid is False
    assert "files" in reason.lower()


def test_yaml_and_dockerfile_validators_accept_valid_content():
    yaml_ok, _ = validate_yaml_content("name: CI\non: [push]\n")
    docker_ok, _ = validate_dockerfile_content("FROM python:3.11-slim\nCMD [\"python\", \"main.py\"]\n")
    assert yaml_ok is True
    assert docker_ok is True


def test_build_artifact_with_retry_returns_issue_after_max_attempts():
    attempts = {"count": 0}

    def build_fn():
        attempts["count"] += 1
        return {"path": "Dockerfile", "content": "invalid", "type": "deploy"}

    artifact, issue = _build_artifact_with_retry(
        name="dockerfile",
        build_fn=build_fn,
        validate_fn=lambda _artifact: (False, "bad format"),
        max_attempts=2,
    )
    assert attempts["count"] == 2
    assert artifact["_validation"]["valid"] is False
    assert issue["error"] == "bad format"
