"""
Tests for the Resume Signal Engine.
Verifies: metrics computation, complexity scoring, artifact validation,
file creation, and LLM artifact formatting.
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile

import pytest


# ── Test Data ──────────────────────────────────────────────────────────

SAMPLE_FILES = {
    "index.html": """<!DOCTYPE html>
<html><head><title>Test</title></head>
<body><h1>Hello</h1><script src="app.js"></script></body>
</html>""",
    "style.css": """body { margin: 0; font-family: sans-serif; }
h1 { color: blue; }
.container { max-width: 800px; margin: 0 auto; }""",
    "app.js": """console.log('Hello World');
function greet(name) { return 'Hello ' + name; }
document.addEventListener('DOMContentLoaded', () => {
    document.querySelector('h1').textContent = greet('User');
});""",
}

SAMPLE_PLAN = {
    "project_name": "Test App",
    "tech_stack": ["HTML", "CSS", "JavaScript"],
    "files": [
        {"path": "index.html", "description": "Main HTML page"},
        {"path": "style.css", "description": "Styles"},
        {"path": "app.js", "description": "App logic"},
    ],
}

SAMPLE_RESULT = {
    "success": True,
    "failed": False,
    "plan": SAMPLE_PLAN,
    "all_code": SAMPLE_FILES,
    "code_files": list(SAMPLE_FILES.keys()),
    "quality_gate": {
        "quality_score": 0.85,
        "passed": True,
    },
    "total_attempts": 1,
    "xp_gained": 15,
    "intent": {
        "project_type": "frontend_app",
        "complexity": "simple",
    },
}


# ── Import tested module ──────────────────────────────────────────────
from agent.resume_signal import (
    _compute_metrics,
    _compute_complexity_score,
    _compute_benchmarks,
    _count_loc,
    _build_file_summary,
    _validate_signals,
    ARTIFACT_FILES,
)


# ── Metrics Tests ─────────────────────────────────────────────────────

class TestMetrics:
    def test_loc_counting(self):
        loc = _count_loc(SAMPLE_FILES)
        assert loc["total_loc"] > 0
        assert len(loc["per_file"]) == 3
        assert loc["per_file"]["index.html"] >= 3
        assert loc["per_file"]["style.css"] >= 3
        assert loc["per_file"]["app.js"] >= 4

    def test_metrics_computation(self):
        metrics = _compute_metrics(SAMPLE_RESULT)
        assert metrics["build_success"] is True
        assert metrics["total_files"] == 3
        assert metrics["total_loc"] >= 10
        assert metrics["quality_score"] == 0.85
        assert metrics["total_attempts"] == 1
        assert "html" in metrics["languages_detected"]
        assert "css" in metrics["languages_detected"]
        assert "js" in metrics["languages_detected"]

    def test_metrics_with_empty_result(self):
        empty = {"all_code": {}, "plan": {}, "quality_gate": {}}
        metrics = _compute_metrics(empty)
        assert metrics["total_files"] == 0
        assert metrics["total_loc"] == 0
        assert metrics["build_success"] is False

    def test_file_extensions(self):
        metrics = _compute_metrics(SAMPLE_RESULT)
        assert ".html" in metrics["file_extensions"]
        assert ".css" in metrics["file_extensions"]
        assert ".js" in metrics["file_extensions"]


# ── Complexity Score Tests ────────────────────────────────────────────

class TestComplexityScore:
    def test_score_range(self):
        metrics = _compute_metrics(SAMPLE_RESULT)
        score = _compute_complexity_score(SAMPLE_PLAN, SAMPLE_FILES, metrics)
        assert 0 <= score["total"] <= 100
        assert 0 <= score["architecture_complexity"] <= 20
        assert 0 <= score["systems_depth"] <= 20
        assert 0 <= score["ai_integration"] <= 20
        assert 0 <= score["production_readiness"] <= 20
        assert 0 <= score["novelty"] <= 20

    def test_score_dimensions_sum(self):
        metrics = _compute_metrics(SAMPLE_RESULT)
        score = _compute_complexity_score(SAMPLE_PLAN, SAMPLE_FILES, metrics)
        parts = (
            score["architecture_complexity"]
            + score["systems_depth"]
            + score["ai_integration"]
            + score["production_readiness"]
            + score["novelty"]
        )
        assert parts <= 100

    def test_empty_project_low_score(self):
        score = _compute_complexity_score({}, {}, {"total_files": 0, "total_loc": 0, "tech_stack": [], "has_tests": False, "has_ci": False, "has_docker": False, "quality_passed": False, "languages_detected": []})
        assert score["total"] < 10

    def test_complex_project_higher_score(self):
        complex_plan = {"tech_stack": ["Python", "FastAPI", "React", "Docker", "PostgreSQL"]}
        complex_metrics = {
            "total_files": 20, "total_loc": 2000, "tech_stack": complex_plan["tech_stack"],
            "has_tests": True, "has_ci": True, "has_docker": True,
            "quality_passed": True, "languages_detected": ["py", "tsx", "css", "json"],
        }
        complex_files = {f"file{i}.py": "x" * 100 for i in range(20)}
        score = _compute_complexity_score(complex_plan, complex_files, complex_metrics)
        assert score["total"] > 40


# ── Benchmarks Tests ──────────────────────────────────────────────────

class TestBenchmarks:
    def test_benchmarks_structure(self):
        metrics = _compute_metrics(SAMPLE_RESULT)
        b = _compute_benchmarks(metrics, 5.0)
        assert b["generation_time_seconds"] == 5.0
        assert b["files_per_second"] > 0
        assert b["loc_per_second"] > 0
        assert b["quality_score"] == 0.85

    def test_zero_time_no_division_error(self):
        metrics = _compute_metrics(SAMPLE_RESULT)
        b = _compute_benchmarks(metrics, 0.0)
        assert b["generation_time_seconds"] == 0.0
        assert b["files_per_second"] > 0  # uses max(0.1, ...) guard


# ── Validation Tests ──────────────────────────────────────────────────

class TestValidation:
    def test_valid_artifacts(self):
        artifacts = {
            "architecture": "# Architecture\nSome content",
            "metrics": json.dumps({"total_files": 3}),
            "resume": "# Resume\n- Built X with Y",
            "diagram": "graph TD\n    A --> B",
        }
        valid, issues = _validate_signals(artifacts)
        assert valid is True
        assert len(issues) == 0

    def test_missing_required(self):
        artifacts = {"architecture": "content"}
        valid, issues = _validate_signals(artifacts)
        assert valid is False
        assert any("metrics" in i for i in issues)

    def test_invalid_json_metrics(self):
        artifacts = {
            "architecture": "content",
            "metrics": "not json",
            "resume": "- bullet",
            "diagram": "graph TD\n    A --> B",
        }
        valid, issues = _validate_signals(artifacts)
        assert valid is False
        assert any("JSON" in i for i in issues)

    def test_invalid_mermaid(self):
        artifacts = {
            "architecture": "content",
            "metrics": json.dumps({"x": 1}),
            "resume": "- bullet",
            "diagram": "this is not a mermaid diagram",
        }
        valid, issues = _validate_signals(artifacts)
        assert valid is False
        assert any("Mermaid" in i for i in issues)

    def test_resume_without_bullets(self):
        artifacts = {
            "architecture": "content",
            "metrics": json.dumps({"x": 1}),
            "resume": "No bullets here, just text",
            "diagram": "graph TD\n    A --> B",
        }
        valid, issues = _validate_signals(artifacts)
        assert valid is False
        assert any("bullet" in i.lower() for i in issues)


# ── File Summary Tests ────────────────────────────────────────────────

class TestFileSummary:
    def test_summary_structure(self):
        summary = _build_file_summary(SAMPLE_FILES)
        assert "index.html" in summary
        assert "style.css" in summary
        assert "app.js" in summary

    def test_summary_truncation(self):
        large_files = {f"file{i}.py": "x" * 1000 for i in range(50)}
        summary = _build_file_summary(large_files, max_chars=500)
        assert len(summary) < 2000
        assert "more files" in summary


# ── Artifact Files Constant Test ──────────────────────────────────────

class TestArtifactFiles:
    def test_all_files_defined(self):
        required_keys = ["architecture", "decisions", "explanation", "metrics", "benchmarks", "readme", "resume", "interview", "recruiter", "diagram"]
        for k in required_keys:
            assert k in ARTIFACT_FILES, f"Missing artifact key: {k}"

    def test_unique_filenames(self):
        filenames = list(ARTIFACT_FILES.values())
        assert len(filenames) == len(set(filenames)), "Duplicate filenames in ARTIFACT_FILES"
