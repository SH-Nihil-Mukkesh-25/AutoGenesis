"""
Resume Signal Engine — converts generated projects into career-ready artifacts.

Produces: architecture docs, engineering decisions, multi-level explanations,
metrics, research README, resume bullets, interview guide, recruiter summary,
complexity score, and Mermaid architecture diagram.
"""
from __future__ import annotations

import json
import logging
import os
import re
import time
from pathlib import Path

from .agent import run_agent

LOGGER = logging.getLogger("autogenesis.resume_signal")

# ---------------------------------------------------------------------------
# Artifact filenames
# ---------------------------------------------------------------------------
ARTIFACT_FILES = {
    "architecture": "architecture.md",
    "decisions": "decisions.md",
    "explanation": "system_explanation.md",
    "metrics": "metrics.json",
    "benchmarks": "benchmarks.json",
    "readme": "README_research.md",
    "resume": "resume_bullets.md",
    "interview": "interview_guide.md",
    "recruiter": "recruiter_summary.md",
    "diagram": "architecture.mmd",
}

# Modes
INTERVIEW_MODE = os.getenv("INTERVIEW_MODE", "true").lower() in ("1", "true", "yes")
RESEARCH_MODE = os.getenv("RESEARCH_MODE", "true").lower() in ("1", "true", "yes")
RECRUITER_MODE = os.getenv("RECRUITER_MODE", "true").lower() in ("1", "true", "yes")


# ═══════════════════════════════════════════════════════════════════════════
# Deterministic Metrics (no LLM needed)
# ═══════════════════════════════════════════════════════════════════════════

def _count_loc(files: dict[str, str]) -> dict:
    """Count lines of code per file and total."""
    per_file = {}
    total = 0
    for path, content in files.items():
        lines = len(content.splitlines())
        per_file[path] = lines
        total += lines
    return {"total_loc": total, "per_file": per_file}


def _compute_metrics(result: dict) -> dict:
    """Compute deterministic project metrics from pipeline result."""
    files = result.get("all_code", {})
    plan = result.get("plan", {})
    quality_gate = result.get("quality_gate", {})

    loc_data = _count_loc(files)
    file_extensions = {}
    for path in files:
        ext = os.path.splitext(path)[1] or "no_ext"
        file_extensions[ext] = file_extensions.get(ext, 0) + 1

    tech_stack = plan.get("tech_stack", [])
    if isinstance(tech_stack, str):
        tech_stack = [tech_stack]

    return {
        "build_success": not result.get("failed", True),
        "total_attempts": result.get("total_attempts", 1),
        "total_files": len(files),
        "total_loc": loc_data["total_loc"],
        "loc_per_file": loc_data["per_file"],
        "file_extensions": file_extensions,
        "tech_stack": tech_stack,
        "quality_score": quality_gate.get("quality_score", 0.0),
        "quality_passed": quality_gate.get("passed", False),
        "xp_gained": result.get("xp_gained", 0),
        "languages_detected": list({
            os.path.splitext(f)[1].lstrip(".")
            for f in files if os.path.splitext(f)[1]
        }),
        "has_tests": any("test" in f.lower() for f in files),
        "has_ci": any(f.startswith(".github/") or "ci" in f.lower() for f in files),
        "has_docker": any("docker" in f.lower() for f in files),
        "dependency_count": len(tech_stack),
    }


def _compute_complexity_score(plan: dict, files: dict, metrics: dict) -> dict:
    """Score project complexity across 5 dimensions (0-100)."""
    file_count = metrics.get("total_files", 0)
    loc = metrics.get("total_loc", 0)
    tech_count = len(metrics.get("tech_stack", []))

    # Architecture complexity (0-20): based on file count and structure
    arch = min(20, int(file_count * 2.5))

    # Systems depth (0-20): LOC and multi-file interactions
    systems = min(20, int(loc / 50))

    # AI integration (0-20): presence of AI-related patterns
    ai_keywords = ["ai", "ml", "model", "neural", "agent", "llm", "gpt", "transformer"]
    ai_score = 0
    plan_desc = json.dumps(plan).lower()
    for kw in ai_keywords:
        if kw in plan_desc:
            ai_score += 3
    ai_score = min(20, ai_score)

    # Production readiness (0-20): tests, CI, Docker, quality
    prod = 0
    if metrics.get("has_tests"):
        prod += 6
    if metrics.get("has_ci"):
        prod += 5
    if metrics.get("has_docker"):
        prod += 5
    if metrics.get("quality_passed"):
        prod += 4
    prod = min(20, prod)

    # Novelty (0-20): tech stack diversity + unique patterns
    novelty = min(20, tech_count * 3 + len(metrics.get("languages_detected", [])) * 2)

    total = arch + systems + ai_score + prod + novelty

    return {
        "total": min(100, total),
        "architecture_complexity": arch,
        "systems_depth": systems,
        "ai_integration": ai_score,
        "production_readiness": prod,
        "novelty": novelty,
    }


def _compute_benchmarks(metrics: dict, generation_time: float) -> dict:
    """Compute performance benchmarks."""
    return {
        "generation_time_seconds": round(generation_time, 2),
        "files_per_second": round(
            metrics.get("total_files", 0) / max(0.1, generation_time), 2
        ),
        "loc_per_second": round(
            metrics.get("total_loc", 0) / max(0.1, generation_time), 2
        ),
        "quality_score": metrics.get("quality_score", 0.0),
        "build_success_rate": 1.0 if metrics.get("build_success") else 0.0,
        "attempts_needed": metrics.get("total_attempts", 1),
    }


# ═══════════════════════════════════════════════════════════════════════════
# LLM-Generated Artifacts
# ═══════════════════════════════════════════════════════════════════════════

def _build_file_summary(files: dict[str, str], max_chars: int = 4000) -> str:
    """Build concise file summary for LLM prompts."""
    lines = []
    char_count = 0
    for path, content in files.items():
        loc = len(content.splitlines())
        preview = content[:200].replace("\n", " ").strip()
        entry = f"- {path} ({loc} lines): {preview}..."
        if char_count + len(entry) > max_chars:
            lines.append(f"  ... and {len(files) - len(lines)} more files")
            break
        lines.append(entry)
        char_count += len(entry)
    return "\n".join(lines)


def _generate_architecture(plan: dict, files: dict[str, str]) -> tuple[str, str]:
    """Generate architecture documentation and Mermaid diagram."""
    file_summary = _build_file_summary(files)
    tech_stack = plan.get("tech_stack", [])
    project_name = plan.get("project_name", "Project")

    prompt = f"""You are a senior software architect writing architecture documentation.

PROJECT: {project_name}
TECH STACK: {', '.join(tech_stack) if isinstance(tech_stack, list) else tech_stack}
FILES:
{file_summary}

Generate architecture documentation with these EXACT sections:

# Architecture Overview

## Component Overview
Describe each major component/module and its responsibility.

## Data Flow
Explain how data flows through the system, from user input to output.

## Module Responsibilities
List each file/module and what it does in 1-2 sentences.

## Deployment Topology
Describe how this system would be deployed (static hosting, server, etc.)

## Technology Choices
Brief justification for each technology used.

Also at the END, include a Mermaid diagram block like:
```mermaid
graph TD
    A[Component] --> B[Component]
```

Write production-quality documentation. Be specific, not generic."""

    result = run_agent(prompt, mode="review")
    text = result.get("response", "") if isinstance(result, dict) else str(result)
    if not text.strip():
        text = result.get("text", "") if isinstance(result, dict) else ""

    # Extract Mermaid diagram
    mermaid = ""
    mermaid_match = re.search(r"```mermaid\s*\n(.*?)```", text, re.DOTALL)
    if mermaid_match:
        mermaid = mermaid_match.group(1).strip()

    # If no mermaid found, generate a basic one
    if not mermaid:
        nodes = []
        for i, f in enumerate(list(files.keys())[:8]):
            name = os.path.basename(f).replace(".", "_")
            nodes.append(f'    F{i}["{os.path.basename(f)}"]')
        if len(nodes) >= 2:
            connections = [f"    F0 --> F{i}" for i in range(1, len(nodes))]
            mermaid = "graph TD\n" + "\n".join(nodes) + "\n" + "\n".join(connections)
        else:
            mermaid = 'graph TD\n    A["Project"] --> B["Output"]'

    return text, mermaid


def _generate_decisions(plan: dict, files: dict[str, str], intent: dict) -> str:
    """Generate engineering decision analysis."""
    tech_stack = plan.get("tech_stack", [])
    project_name = plan.get("project_name", "Project")

    prompt = f"""You are a principal engineer writing an engineering decision document.

PROJECT: {project_name}
TECH STACK: {', '.join(tech_stack) if isinstance(tech_stack, list) else tech_stack}
PROJECT TYPE: {intent.get('project_type', 'web application')}
COMPLEXITY: {intent.get('complexity', 'standard')}
FILES: {', '.join(list(files.keys())[:15])}

Generate an engineering decisions document with these EXACT sections:

# Engineering Decisions

## Stack Selection
Why was this specific stack chosen? What problem does each technology solve?

## Tradeoffs
What tradeoffs were made? What was gained and what was sacrificed?

## Alternatives Considered
What other stacks/approaches could have been used? Why weren't they?

## Scaling Implications
How would this architecture scale? What would need to change at 10x/100x load?

## Security Considerations
What security measures are in place? What would need to be added for production?

Be specific and technical. Reference actual files and technologies used."""

    result = run_agent(prompt, mode="review")
    text = result.get("response", "") if isinstance(result, dict) else str(result)
    return text if text.strip() else "# Engineering Decisions\n\nNo decisions analysis available."


def _generate_explanation(plan: dict, files: dict[str, str]) -> str:
    """Generate 3-level system explanation."""
    file_summary = _build_file_summary(files, max_chars=2000)
    project_name = plan.get("project_name", "Project")

    prompt = f"""You are a technical writer creating a multi-level explanation of a software system.

PROJECT: {project_name}
TECH STACK: {plan.get('tech_stack', [])}
FILES:
{file_summary}

Generate explanations at THREE levels with these EXACT headers:

# System Explanation

## 🟢 Beginner Level
Explain what this project does in simple terms. No jargon. Like you're explaining to someone who has never coded. Use analogies.

## 🔵 Engineer Level
Explain the architecture, design patterns, and implementation details. Assume knowledge of programming concepts.

## 🔴 Senior Engineer Level
Discuss the architectural decisions, tradeoffs, scalability considerations, potential failure modes, and how you'd evolve this system. Be brutally specific.

Each section should be 3-5 paragraphs. Be specific to THIS project, not generic."""

    result = run_agent(prompt, mode="review")
    text = result.get("response", "") if isinstance(result, dict) else str(result)
    return text if text.strip() else "# System Explanation\n\nNo explanation available."


def _generate_readme(plan: dict, files: dict[str, str], metrics: dict) -> str:
    """Generate research-style README."""
    project_name = plan.get("project_name", "Project")
    tech_stack = plan.get("tech_stack", [])
    file_list = "\n".join(f"- `{f}`" for f in list(files.keys())[:15])

    prompt = f"""You are an MIT researcher writing a research-style README for a software project.

PROJECT: {project_name}
TECH STACK: {', '.join(tech_stack) if isinstance(tech_stack, list) else tech_stack}
FILES: {metrics.get('total_files', 0)} files, {metrics.get('total_loc', 0)} lines of code
QUALITY SCORE: {metrics.get('quality_score', 0.0):.2f}/1.0
FILE LIST:
{file_list}

Generate a research-style README with these EXACT sections:

# {project_name}

## Abstract
One paragraph summary of the project.

## Problem Statement
What problem does this solve? Why does it matter?

## Motivation
Why was this built? What gap does it fill?

## Architecture
High-level architecture description with component interactions.

## Implementation
Key implementation details, algorithms, and data structures used.

## Results
What was achieved? Include metrics: {metrics.get('total_files', 0)} files, {metrics.get('total_loc', 0)} LOC, quality score {metrics.get('quality_score', 0.0):.2f}.

## Limitations
What are the current limitations? What doesn't work perfectly?

## Future Work
What would be done next to improve this project?

## Getting Started
How to run this project locally.

Write at an MIT project-level quality. Be specific, not generic. Use actual project details."""

    result = run_agent(prompt, mode="review")
    text = result.get("response", "") if isinstance(result, dict) else str(result)
    return text if text.strip() else f"# {project_name}\n\nREADME generation unavailable."


def _generate_resume_bullets(plan: dict, metrics: dict) -> str:
    """Generate quantified resume bullet points."""
    project_name = plan.get("project_name", "Project")
    tech_stack = plan.get("tech_stack", [])

    prompt = f"""You are a career coach writing resume bullet points for a software engineer.

PROJECT: {project_name}
TECH STACK: {', '.join(tech_stack) if isinstance(tech_stack, list) else tech_stack}
METRICS:
- {metrics.get('total_files', 0)} files generated
- {metrics.get('total_loc', 0)} lines of code
- Quality score: {metrics.get('quality_score', 0.0):.0%}
- Build success: {metrics.get('build_success', False)}
- Languages: {', '.join(metrics.get('languages_detected', []))}
- Has tests: {metrics.get('has_tests', False)}
- Has CI/CD: {metrics.get('has_ci', False)}
- Has Docker: {metrics.get('has_docker', False)}

Generate 6-8 resume bullet points. Rules:
1. Start each with a strong action verb (Designed, Built, Implemented, Architected, Engineered, Developed)
2. Quantify EVERYTHING — use the real metrics above
3. Mention specific technologies
4. Focus on impact and complexity
5. Format as markdown list items starting with `-`

Example format:
- Architected and implemented a full-stack web application using [tech], comprising {metrics.get('total_files', 0)} modules and {metrics.get('total_loc', 0)}+ lines of production code
- Engineered automated build pipeline achieving {metrics.get('quality_score', 0.0):.0%} quality gate pass rate across {metrics.get('total_attempts', 1)} optimization iterations

Make them impressive but truthful. Use the REAL numbers provided."""

    result = run_agent(prompt, mode="review")
    text = result.get("response", "") if isinstance(result, dict) else str(result)
    if text.strip():
        return f"# Resume Bullet Points\n\n{text}"
    return "# Resume Bullet Points\n\nNo bullets available."


def _generate_interview_guide(plan: dict, files: dict[str, str]) -> str:
    """Generate interview preparation guide."""
    project_name = plan.get("project_name", "Project")
    tech_stack = plan.get("tech_stack", [])
    file_list = ", ".join(list(files.keys())[:10])

    prompt = f"""You are a senior engineering interviewer preparing a candidate's talking points.

PROJECT: {project_name}
TECH STACK: {', '.join(tech_stack) if isinstance(tech_stack, list) else tech_stack}
FILES: {file_list}

Generate an interview preparation guide with these EXACT sections:

# Interview Preparation Guide

## System Design Questions
List 5 system design questions an interviewer might ask about this project, with brief suggested answers.

## Tradeoff Discussions
List 4 tradeoff discussions that could come up. For each, state the tradeoff and how to discuss it.

## Failure Scenarios
List 3 "what could go wrong" scenarios and how you'd handle them.

## Scaling Strategies
Describe 3 ways to scale this system, from simple to complex.

## Deep Dive Topics
List 4 areas where an interviewer might ask you to go deeper. For each, outline key talking points.

## Common Follow-Up Questions
List 5 follow-up questions and strong answers.

Be specific to THIS project. Reference actual technologies and architecture patterns used."""

    result = run_agent(prompt, mode="review")
    text = result.get("response", "") if isinstance(result, dict) else str(result)
    return text if text.strip() else "# Interview Preparation Guide\n\nNo guide available."


def _generate_recruiter_summary(plan: dict, metrics: dict) -> str:
    """Generate a recruiter-friendly project summary."""
    project_name = plan.get("project_name", "Project")
    tech_stack = plan.get("tech_stack", [])

    prompt = f"""Write a 3-4 sentence recruiter-friendly summary of this software project.

PROJECT: {project_name}
TECH STACK: {', '.join(tech_stack) if isinstance(tech_stack, list) else tech_stack}
STATS: {metrics.get('total_files', 0)} files, {metrics.get('total_loc', 0)} LOC, quality {metrics.get('quality_score', 0.0):.0%}

The summary should:
1. Explain what was built in plain English
2. Highlight the most impressive technical aspects
3. Mention specific technologies used
4. Convey engineering depth without jargon

Format as: # Recruiter Summary followed by the paragraph. Nothing else."""

    result = run_agent(prompt, mode="review")
    text = result.get("response", "") if isinstance(result, dict) else str(result)
    if text.strip():
        if not text.strip().startswith("#"):
            text = f"# Recruiter Summary\n\n{text}"
        return text
    return f"# Recruiter Summary\n\n{project_name} is a software project built with {', '.join(tech_stack) if isinstance(tech_stack, list) else tech_stack}."


# ═══════════════════════════════════════════════════════════════════════════
# Validation
# ═══════════════════════════════════════════════════════════════════════════

def _validate_signals(artifacts: dict[str, str]) -> tuple[bool, list[str]]:
    """Validate generated signal artifacts for completeness."""
    issues = []

    required = ["architecture", "metrics", "resume", "diagram"]
    for key in required:
        if key not in artifacts or not artifacts[key].strip():
            issues.append(f"Missing or empty artifact: {key}")

    # Check metrics is valid JSON
    if "metrics" in artifacts:
        try:
            json.loads(artifacts["metrics"])
        except (json.JSONDecodeError, TypeError):
            issues.append("metrics.json is not valid JSON")

    # Check benchmarks is valid JSON
    if "benchmarks" in artifacts:
        try:
            json.loads(artifacts["benchmarks"])
        except (json.JSONDecodeError, TypeError):
            issues.append("benchmarks.json is not valid JSON")

    # Check Mermaid diagram has valid start keyword
    if "diagram" in artifacts:
        diagram = artifacts["diagram"].strip()
        if not any(kw in diagram.lower() for kw in ["graph", "flowchart", "sequencediagram", "classDiagram", "statediagram"]):
            if not any(kw in diagram for kw in ["graph", "flowchart", "sequenceDiagram", "classDiagram", "stateDiagram"]):
                issues.append("Mermaid diagram missing valid start keyword (graph/flowchart)")

    # Check resume has bullet points
    if "resume" in artifacts:
        if "-" not in artifacts["resume"]:
            issues.append("Resume bullets missing list items (no '-' found)")

    return len(issues) == 0, issues


# ═══════════════════════════════════════════════════════════════════════════
# Main Entry Point
# ═══════════════════════════════════════════════════════════════════════════

def generate_resume_signals(
    result: dict,
    output_dir: str,
    generation_time: float = 0.0,
) -> dict:
    """
    Main entry — generate all resume signal artifacts.

    Args:
        result: Full pipeline result dict (plan, all_code, quality_gate, etc.)
        output_dir: Project output directory
        generation_time: Total generation time in seconds

    Returns:
        Dict with all artifacts and metadata
    """
    start = time.time()
    LOGGER.info("Starting resume signal generation...")

    plan = result.get("plan", {})
    files = result.get("all_code", {})
    intent = result.get("intent", {})

    if not files:
        LOGGER.warning("No files in result — skipping signal generation")
        return {"success": False, "error": "No generated files to analyze"}

    artifacts: dict[str, str] = {}

    # ── Deterministic artifacts (fast, no LLM) ──────────────────
    metrics = _compute_metrics(result)
    artifacts["metrics"] = json.dumps(metrics, indent=2)

    benchmarks = _compute_benchmarks(metrics, generation_time)
    artifacts["benchmarks"] = json.dumps(benchmarks, indent=2)

    complexity = _compute_complexity_score(plan, files, metrics)

    # ── LLM-generated artifacts ─────────────────────────────────
    try:
        arch_doc, mermaid = _generate_architecture(plan, files)
        artifacts["architecture"] = arch_doc
        artifacts["diagram"] = mermaid
    except Exception as e:
        LOGGER.error("Architecture generation failed: %s", e)
        artifacts["architecture"] = "# Architecture\n\nGeneration failed."
        artifacts["diagram"] = 'graph TD\n    A["Project"] --> B["Output"]'

    try:
        artifacts["decisions"] = _generate_decisions(plan, files, intent)
    except Exception as e:
        LOGGER.error("Decisions generation failed: %s", e)
        artifacts["decisions"] = "# Engineering Decisions\n\nGeneration failed."

    try:
        artifacts["explanation"] = _generate_explanation(plan, files)
    except Exception as e:
        LOGGER.error("Explanation generation failed: %s", e)
        artifacts["explanation"] = "# System Explanation\n\nGeneration failed."

    if RESEARCH_MODE:
        try:
            artifacts["readme"] = _generate_readme(plan, files, metrics)
        except Exception as e:
            LOGGER.error("README generation failed: %s", e)
            artifacts["readme"] = "# README\n\nGeneration failed."

    try:
        artifacts["resume"] = _generate_resume_bullets(plan, metrics)
    except Exception as e:
        LOGGER.error("Resume bullets generation failed: %s", e)
        artifacts["resume"] = "# Resume Bullet Points\n\nGeneration failed."

    if INTERVIEW_MODE:
        try:
            artifacts["interview"] = _generate_interview_guide(plan, files)
        except Exception as e:
            LOGGER.error("Interview guide generation failed: %s", e)
            artifacts["interview"] = "# Interview Guide\n\nGeneration failed."

    if RECRUITER_MODE:
        try:
            artifacts["recruiter"] = _generate_recruiter_summary(plan, metrics)
        except Exception as e:
            LOGGER.error("Recruiter summary generation failed: %s", e)
            artifacts["recruiter"] = "# Recruiter Summary\n\nGeneration failed."

    # ── Validate ────────────────────────────────────────────────
    valid, issues = _validate_signals(artifacts)
    if not valid:
        LOGGER.warning("Signal validation issues: %s", issues)

    # ── Write to disk ───────────────────────────────────────────
    artifacts_dir = os.path.join(output_dir, "artifacts")
    os.makedirs(artifacts_dir, exist_ok=True)

    for key, filename in ARTIFACT_FILES.items():
        if key in artifacts:
            filepath = os.path.join(artifacts_dir, filename)
            try:
                with open(filepath, "w", encoding="utf-8") as f:
                    f.write(artifacts[key])
            except OSError as e:
                LOGGER.error("Failed to write %s: %s", filepath, e)

    elapsed = time.time() - start
    LOGGER.info("Resume signals generated in %.1fs (%d artifacts)", elapsed, len(artifacts))

    return {
        "success": True,
        "artifacts": artifacts,
        "complexity_score": complexity,
        "metrics": metrics,
        "benchmarks": benchmarks,
        "validation": {"valid": valid, "issues": issues},
        "generation_time": round(elapsed, 2),
        "artifacts_dir": artifacts_dir,
        "files_written": list(ARTIFACT_FILES.values()),
    }
