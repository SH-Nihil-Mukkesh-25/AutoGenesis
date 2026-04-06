"""
Validation helpers for generated artifacts.
"""
from __future__ import annotations

import ast


def validate_yaml_content(content: str) -> tuple[bool, str]:
    if not content or not content.strip():
        return False, "YAML content is empty"
    try:
        import yaml  # type: ignore

        parsed = yaml.safe_load(content)
        if parsed is None:
            return False, "YAML content parsed as null/empty"
        return True, ""
    except Exception as exc:
        return False, f"YAML parse error: {exc}"


def validate_dockerfile_content(content: str) -> tuple[bool, str]:
    if not content or not content.strip():
        return False, "Dockerfile content is empty"
    lines = [line.strip() for line in content.splitlines() if line.strip()]
    if not lines:
        return False, "Dockerfile has no instructions"
    if not lines[0].upper().startswith("FROM "):
        return False, "Dockerfile must start with FROM"
    if not any(line.upper().startswith("CMD ") or line.upper().startswith("ENTRYPOINT ") for line in lines):
        return False, "Dockerfile should include CMD or ENTRYPOINT"
    return True, ""


def validate_test_content(filename: str, content: str) -> tuple[bool, str]:
    if not content or not content.strip():
        return False, "Test file content is empty"

    lower = filename.lower()
    if lower.endswith(".py"):
        try:
            ast.parse(content)
        except SyntaxError as exc:
            return False, f"Python syntax error in test file: {exc}"
        if "def test_" not in content and "pytest" not in content:
            return False, "Python test file does not contain test cases"
        return True, ""

    if lower.endswith(".js") or lower.endswith(".ts") or lower.endswith(".tsx"):
        if "test(" not in content and "describe(" not in content:
            return False, "JS/TS test file does not contain test()/describe() blocks"
        return True, ""

    if lower.endswith(".html"):
        # HTML test output is not acceptable as an automated test artifact.
        return False, "HTML output is not a valid automated test artifact"

    return False, f"Unsupported test file extension: {filename}"


def validate_plan_schema(plan: dict) -> tuple[bool, str]:
    if not isinstance(plan, dict):
        return False, "Plan is not a JSON object"

    files = plan.get("files")
    if not isinstance(files, list) or not files:
        return False, "Plan must contain a non-empty files list"

    for index, file_item in enumerate(files):
        if not isinstance(file_item, dict):
            return False, f"File entry at index {index} is not an object"
        path = str(file_item.get("path", "")).strip()
        if not path:
            return False, f"File entry at index {index} has empty path"
        if path.startswith("/") or ".." in path.replace("\\", "/").split("/"):
            return False, f"Invalid file path at index {index}: {path}"
        language = str(file_item.get("language", "")).strip()
        description = str(file_item.get("description", "")).strip()
        if not language and not description:
            return False, f"File entry at index {index} should include language or description"

    tech_stack = plan.get("tech_stack", [])
    if tech_stack and not isinstance(tech_stack, list):
        return False, "tech_stack must be a list when provided"

    phases = plan.get("phases", [])
    if phases and not isinstance(phases, list):
        return False, "phases must be a list when provided"

    # Optional fields — log warning if missing but don't fail
    import logging
    _logger = logging.getLogger("autogenesis.validators")
    if not plan.get("runtime_command"):
        _logger.info("plan schema: runtime_command field missing (optional)")
    if not plan.get("entry_point"):
        _logger.info("plan schema: entry_point field missing (optional)")

    return True, ""
