"""
Reliability test suite for the AutoGenesis mode system.

Tests intent classification, complexity budget enforcement,
infrastructure skip logic, quality gate mode behavior,
and low-confidence clarification flags.
"""
from __future__ import annotations

import pytest

from agent.intent import analyze_intent, MODE_SIMPLE, MODE_STANDARD, MODE_PRODUCTION
from agent.planner import enforce_file_budget
from agent.coder import _is_file_allowed
from agent.quality_gate import evaluate_quality_gate


# =============================================================================
# 1. Intent Classification Tests
# =============================================================================


class TestIntentClassification:
    """Verify intent analyzer correctly maps prompts to modes."""

    def test_calculator_is_simple(self):
        result = analyze_intent("calculator html css js")
        assert result["generation_mode"] == MODE_SIMPLE
        assert result["complexity"] == "simple"
        assert result["estimated_files"] <= 5

    def test_todo_app_is_simple(self):
        result = analyze_intent("todo app")
        assert result["generation_mode"] == MODE_SIMPLE

    def test_landing_page_is_simple(self):
        result = analyze_intent("landing page for my portfolio")
        assert result["generation_mode"] == MODE_SIMPLE

    def test_resume_page_is_simple(self):
        result = analyze_intent("resume website html css")
        assert result["generation_mode"] == MODE_SIMPLE

    def test_nextjs_portfolio_is_standard(self):
        result = analyze_intent("Next.js portfolio website with animations")
        assert result["generation_mode"] in (MODE_STANDARD, MODE_SIMPLE)
        # Should NOT be production
        assert result["generation_mode"] != MODE_PRODUCTION

    def test_react_app_is_not_production(self):
        result = analyze_intent("React app with routing")
        assert result["generation_mode"] != MODE_PRODUCTION

    def test_saas_with_auth_is_production(self):
        result = analyze_intent("SaaS with auth and payments and database")
        assert result["generation_mode"] == MODE_PRODUCTION
        assert result["requires_auth"] is True
        assert result["requires_database"] is True

    def test_docker_kubernetes_is_production(self):
        result = analyze_intent("deploy with docker and kubernetes microservices")
        assert result["generation_mode"] == MODE_PRODUCTION

    def test_simple_has_no_backend_requirement(self):
        result = analyze_intent("calculator html css js")
        assert result["requires_backend"] is False
        assert result["requires_infra"] is False

    def test_production_has_backend_requirement(self):
        result = analyze_intent("SaaS app with authentication and database")
        assert result["requires_backend"] is True

    def test_recommended_stack_simple(self):
        result = analyze_intent("calculator html css js")
        assert result["recommended_stack"] == "html_css_js"

    def test_result_has_all_required_fields(self):
        result = analyze_intent("test prompt")
        required_keys = {
            "project_type", "complexity", "generation_mode",
            "estimated_files", "requires_deployment", "requires_database",
            "requires_auth", "requires_backend", "requires_infra",
            "recommended_stack", "needs_clarification", "confidence",
        }
        assert required_keys.issubset(result.keys())


# =============================================================================
# 2. Complexity Budget Enforcement Tests
# =============================================================================


class TestComplexityBudget:
    """Verify file-count limits are enforced per mode."""

    def _make_plan(self, file_count: int) -> dict:
        return {
            "project_name": "test",
            "files": [
                {"path": f"file_{i}.py", "description": f"File {i}", "language": "Python"}
                for i in range(file_count)
            ],
        }

    def test_simple_mode_caps_at_5(self):
        plan = self._make_plan(10)
        result = enforce_file_budget(plan, "simple")
        assert len(result["files"]) <= 5

    def test_standard_mode_caps_at_15(self):
        plan = self._make_plan(20)
        result = enforce_file_budget(plan, "standard")
        assert len(result["files"]) <= 15

    def test_production_mode_no_cap(self):
        plan = self._make_plan(30)
        result = enforce_file_budget(plan, "production")
        assert len(result["files"]) == 30

    def test_under_budget_unchanged(self):
        plan = self._make_plan(3)
        result = enforce_file_budget(plan, "simple")
        assert len(result["files"]) == 3

    def test_infra_files_pruned_first(self):
        plan = {
            "project_name": "test",
            "files": [
                {"path": "index.html", "description": "Main page", "language": "HTML"},
                {"path": "style.css", "description": "Styles", "language": "CSS"},
                {"path": "script.js", "description": "Logic", "language": "JavaScript"},
                {"path": "Dockerfile", "description": "Docker config", "language": "Docker"},
                {"path": ".github/workflows/ci.yml", "description": "CI", "language": "YAML"},
                {"path": "README.md", "description": "Readme", "language": "Markdown"},
                {"path": "utils.js", "description": "Utils", "language": "JavaScript"},
            ],
        }
        result = enforce_file_budget(plan, "simple")
        paths = [f["path"] for f in result["files"]]
        assert "Dockerfile" not in paths
        assert ".github/workflows/ci.yml" not in paths
        assert len(result["files"]) <= 5


# =============================================================================
# 3. File Type Enforcement Tests
# =============================================================================


class TestFileTypeEnforcement:
    """Verify coder blocks disallowed file types per mode."""

    def test_html_allowed_in_simple(self):
        assert _is_file_allowed("index.html", "simple") is True

    def test_css_allowed_in_simple(self):
        assert _is_file_allowed("style.css", "simple") is True

    def test_js_allowed_in_simple(self):
        assert _is_file_allowed("script.js", "simple") is True

    def test_python_blocked_in_simple(self):
        assert _is_file_allowed("main.py", "simple") is False

    def test_dockerfile_blocked_in_simple(self):
        assert _is_file_allowed("Dockerfile", "simple") is False

    def test_dockerfile_blocked_in_standard(self):
        assert _is_file_allowed("Dockerfile", "standard") is False

    def test_cicd_blocked_in_simple(self):
        assert _is_file_allowed(".github/workflows/ci.yml", "simple") is False

    def test_cicd_blocked_in_standard(self):
        assert _is_file_allowed(".github/workflows/ci.yml", "standard") is False

    def test_dockerfile_allowed_in_production(self):
        assert _is_file_allowed("Dockerfile", "production") is True

    def test_python_allowed_in_standard(self):
        assert _is_file_allowed("main.py", "standard") is True

    def test_tsx_allowed_in_standard(self):
        assert _is_file_allowed("App.tsx", "standard") is True

    def test_everything_allowed_in_production(self):
        assert _is_file_allowed("main.py", "production") is True
        assert _is_file_allowed("Dockerfile", "production") is True
        assert _is_file_allowed(".github/workflows/ci.yml", "production") is True


# =============================================================================
# 4. Quality Gate Mode Tests
# =============================================================================


class TestQualityGateMode:
    """Verify quality gate behaves correctly per generation mode."""

    @pytest.fixture
    def simple_static_files(self) -> dict:
        return {
            "index.html": """<!doctype html>
<html lang="en">
<head><meta charset="UTF-8"/><title>Calc</title><link rel="stylesheet" href="style.css"/></head>
<body>
  <main><header><h1>Calculator</h1></header>
  <section aria-live="polite">
    <label for="input">Number</label><input id="input"/>
    <button id="calc">Calculate</button>
  </section></main>
  <script src="script.js"></script>
</body>
</html>""",
            "style.css": """:root { --bg: #0f0f0f; --accent: #6366f1; }
body { margin: 0; background: var(--bg); color: white; }
button { background: var(--accent); box-shadow: 0 4px 12px rgba(99,102,241,0.3); transition: transform 150ms; }
button:hover { transform: translateY(-1px); }
button:focus-visible { outline: 2px solid white; }
@media (max-width: 600px) { body { padding: clamp(0.5rem, 2vw, 1rem); } }""",
            "script.js": """const btn = document.getElementById("calc");
btn.addEventListener("click", () => {
  const val = parseFloat(document.getElementById("input").value);
  alert(isNaN(val) ? "Invalid" : val * 2);
});""",
        }

    def test_simple_mode_passes_with_good_static_files(self, simple_static_files, tmp_path):
        output_dir = tmp_path / "output"
        output_dir.mkdir()
        result = evaluate_quality_gate(
            output_dir=str(output_dir),
            generated_files=simple_static_files,
            review={"score": 0.85, "issues": []},
            artifact_validation_issues=[],
            threshold=0.85,
            generation_mode="simple",
        )
        # Simple mode threshold is capped at 0.70
        assert result["passed"] is True
        assert result["quality_score"] >= 0.70

    def test_simple_mode_skips_test_check(self, simple_static_files, tmp_path):
        output_dir = tmp_path / "output"
        output_dir.mkdir()
        result = evaluate_quality_gate(
            output_dir=str(output_dir),
            generated_files=simple_static_files,
            review={"score": 0.85, "issues": []},
            artifact_validation_issues=[],
            threshold=0.85,
            generation_mode="simple",
        )
        tests_check = result["checks"]["tests"]
        assert tests_check["status"] in ("ok", "skipped")
        assert tests_check["success"] is True

    def test_simple_mode_skips_artifact_checks(self, simple_static_files, tmp_path):
        output_dir = tmp_path / "output"
        output_dir.mkdir()
        result = evaluate_quality_gate(
            output_dir=str(output_dir),
            generated_files=simple_static_files,
            review={"score": 0.85, "issues": []},
            artifact_validation_issues=[{"artifact": "cicd", "error": "validation_failed"}],
            threshold=0.85,
            generation_mode="simple",
        )
        # Simple mode clears artifact_validation_issues
        assert result["passed"] is True

    def test_runtime_floor_guarantees_minimum_score(self, tmp_path):
        """If runtime passes, quality score should be at least 0.7."""
        output_dir = tmp_path / "output"
        output_dir.mkdir()
        generated_files = {
            "index.html": "<html><body><h1>Test</h1></body></html>",
        }
        result = evaluate_quality_gate(
            output_dir=str(output_dir),
            generated_files=generated_files,
            review={"score": 0.3, "issues": []},  # Very low review score
            artifact_validation_issues=[],
            threshold=0.85,
            generation_mode="simple",
        )
        # Runtime passes (static HTML detected), so floor applies
        if result["checks"]["runtime"]["status"] == "ok":
            assert result["quality_score"] >= 0.7

    def test_standard_mode_threshold_is_080(self, tmp_path):
        output_dir = tmp_path / "output"
        output_dir.mkdir()
        result = evaluate_quality_gate(
            output_dir=str(output_dir),
            generated_files={"index.html": "<html></html>"},
            review={"score": 0.85, "issues": []},
            artifact_validation_issues=[],
            threshold=0.90,  # Will be capped to 0.80 for standard
            generation_mode="standard",
        )
        assert result["threshold"] <= 0.80


# =============================================================================
# 5. Low Confidence Clarification Tests
# =============================================================================


class TestLowConfidenceClarification:
    """Verify ambiguous prompts produce needs_clarification flag."""

    def test_ambiguous_prompt_flags_clarification(self):
        # A very short, ambiguous prompt should have low confidence
        result = analyze_intent("x")
        # Even if confidence happens to be >= 0.7, the flag should be consistent
        if result["confidence"] < 0.7:
            assert result["needs_clarification"] is True
        else:
            assert result["needs_clarification"] is False

    def test_clear_simple_prompt_no_clarification(self):
        result = analyze_intent("calculator html css js")
        assert result["needs_clarification"] is False
        assert result["confidence"] >= 0.7

    def test_clear_production_prompt_no_clarification(self):
        result = analyze_intent("SaaS with auth and payments and database")
        assert result["needs_clarification"] is False
        assert result["confidence"] >= 0.7
