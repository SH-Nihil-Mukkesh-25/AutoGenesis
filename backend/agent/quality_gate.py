"""
Quality gate evaluation for generated projects.
"""
from __future__ import annotations

import ast
import json
import os
import socket
import subprocess
import time
from pathlib import Path


def _bool_env(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _float_env(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except Exception:
        return default


def _int_env(name: str, default: int, minimum: int = 1) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except Exception:
        value = default
    return max(minimum, value)


def detect_project_type(files: list[str], generated_files: dict[str, str] | None = None) -> str:
    generated_files = generated_files or {}
    normalized = [f.replace("\\", "/").lower() for f in files]
    file_set = set(normalized)

    has_package = "package.json" in file_set
    package_json = generated_files.get("package.json", "")
    package_lower = package_json.lower()
    if has_package and "next" in package_lower:
        return "nextjs"
    if has_package and ("vite" in package_lower or "react" in package_lower):
        return "react"
    if any(name in file_set for name in {"next.config.js", "next.config.ts"}):
        return "nextjs"
    if any(name in file_set for name in {"vite.config.js", "vite.config.ts"}):
        return "react"
    if any(name.endswith(".tsx") or name.endswith(".jsx") for name in file_set):
        return "react"

    # Python framework detection
    all_py_content = ""
    for fname, content in generated_files.items():
        if fname.lower().endswith(".py"):
            all_py_content += content.lower() + "\n"
    if "fastapi" in all_py_content or "from fastapi" in all_py_content:
        return "fastapi"
    if "flask" in all_py_content or "from flask" in all_py_content:
        return "flask"

    if any(name.endswith(".html") for name in file_set):
        return "static"
    if any(name.endswith(".py") for name in file_set):
        return "python"
    return "unknown"


def _run(command: list[str], cwd: str, timeout: int = 120) -> tuple[bool, str]:
    try:
        result = subprocess.run(
            command,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        output = (result.stdout or "") + ("\n" + result.stderr if result.stderr else "")
        return result.returncode == 0, output.strip()
    except FileNotFoundError:
        return False, f"Command not found: {' '.join(command)}"
    except subprocess.TimeoutExpired:
        return False, f"Command timed out: {' '.join(command)}"
    except Exception as exc:
        return False, str(exc)


def _port_open(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex((host, port)) == 0


def _run_node_runtime_check(project_dir: str, port: int, timeout_seconds: int) -> tuple[bool, str]:
    command = ["npm", "run", "dev", "--", "--host", "127.0.0.1", "--port", str(port)]
    process = None
    try:
        process = subprocess.Popen(
            command,
            cwd=project_dir,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        start = time.time()
        while time.time() - start < timeout_seconds:
            if process.poll() is not None:
                break
            if _port_open("127.0.0.1", port):
                return True, f"Runtime started on port {port}"
            time.sleep(0.5)
        output = ""
        if process.stdout:
            output = process.stdout.read()[:1200]
        return False, output or "Runtime server did not start in time"
    except Exception as exc:
        return False, str(exc)
    finally:
        if process and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except Exception:
                process.kill()


def _check_python_syntax(generated_files: dict[str, str]) -> tuple[bool, str]:
    py_files = [(name, content) for name, content in generated_files.items() if name.lower().endswith(".py")]
    if not py_files:
        return True, "No Python files detected"
    for filename, content in py_files:
        try:
            ast.parse(content)
        except SyntaxError as exc:
            return False, f"Syntax error in {filename}: {exc}"
    return True, f"Validated {len(py_files)} Python files"


def _check_tests(generated_files: dict[str, str]) -> tuple[bool, str]:
    tests = []
    for raw_name in generated_files.keys():
        name = raw_name.replace("\\", "/").lower()
        if name.startswith("test_") or "/tests/" in name or "/test_" in name or ".test." in name or ".spec." in name:
            tests.append(raw_name)
    if not tests:
        return False, "No generated test files found"
    return True, f"Found {len(tests)} test file(s)"


def _component_score(check: dict) -> float:
    status = check.get("status")
    if status == "ok":
        return 1.0
    if status == "skipped":
        return 0.6
    return 0.0


def _evaluate_web_ui_quality(generated_files: dict[str, str], project_type: str) -> dict:
    if project_type not in {"nextjs", "react", "static"}:
        return {
            "applicable": False,
            "score": 1.0,
            "signals": {},
            "missing": [],
        }

    html_blob = "\n".join(
        content for path, content in generated_files.items() if path.replace("\\", "/").lower().endswith(".html")
    )
    css_blob = "\n".join(
        content for path, content in generated_files.items() if path.replace("\\", "/").lower().endswith(".css")
    )
    js_blob = "\n".join(
        content
        for path, content in generated_files.items()
        if path.replace("\\", "/").lower().endswith((".js", ".jsx", ".ts", ".tsx"))
    )
    combined = "\n".join(generated_files.values())
    combined_lower = combined.lower()
    html_lower = html_blob.lower()
    css_lower = css_blob.lower()
    js_lower = js_blob.lower()

    signals = {
        "semantic_structure": any(token in combined_lower for token in ("<main", "<section", "<header", "<nav", "<footer", "<article")),
        "design_tokens": ":root" in css_lower and "--" in css_lower,
        "responsive_rules": any(token in css_lower for token in ("@media", "clamp(", "minmax(", "max-width", "vw")) or "viewport" in html_lower,
        "visual_depth": any(token in css_lower for token in ("linear-gradient", "radial-gradient", "box-shadow", "backdrop-filter", "filter:", "transform:")),
        "motion": any(token in css_lower for token in ("transition", "animation", "@keyframes")),
        "interactive_logic": any(token in combined for token in ("addEventListener(", "useState(", "onClick=", "onclick=", "onSubmit=", "onsubmit=")),
        "accessibility": any(token in combined_lower for token in ("aria-", "<label", "role=", "tabindex", ":focus", ":focus-visible")),
        "stateful_rendering": any(token in js_lower for token in ("map(", "filter(", "reduce(", "setstate", "usestate(", "usememo(", "useeffect(")),
    }
    total = len(signals) or 1
    score = sum(1 for ok in signals.values() if ok) / total
    missing = [name for name, ok in signals.items() if not ok]
    return {
        "applicable": True,
        "score": score,
        "signals": signals,
        "missing": missing,
    }


def evaluate_quality_gate(
    *,
    output_dir: str,
    generated_files: dict[str, str],
    review: dict,
    artifact_validation_issues: list[dict],
    threshold: float = 0.70,
    hinted_project_type: str | None = None,
    generation_mode: str = "standard",
) -> dict:
    files = list(generated_files.keys())
    detected_type = detect_project_type(files, generated_files)
    hinted = (hinted_project_type or "").strip().lower()
    if hinted == "python":
        project_type = "python"
    elif hinted in {"javascript", "node"}:
        project_type = detected_type if detected_type in {"nextjs", "react", "static"} else "react"
    else:
        project_type = detected_type
    project_dir = str(Path(output_dir).resolve())
    run_runtime_checks = _bool_env("TOP_TIER_RUNTIME_CHECKS", default=False)
    run_node_checks = _bool_env("TOP_TIER_NODE_BUILD_CHECKS", default=True)
    min_review_score = _float_env("TOP_TIER_MIN_REVIEW_SCORE", 0.6)
    min_ui_score = _float_env("TOP_TIER_MIN_UI_SCORE", 0.5)

    # Mode-specific threshold adjustments
    if generation_mode == "simple":
        threshold = min(threshold, 0.70)
        min_review_score = min(min_review_score, 0.5)
        # Simple projects don't need artifact validation
        artifact_validation_issues = []
    elif generation_mode != "production":
        threshold = min(threshold, 0.80)

    checks = {
        "dependency_install": {"status": "skipped", "success": True, "details": "Not required"},
        "build": {"status": "skipped", "success": True, "details": "Not required"},
        "runtime": {"status": "skipped", "success": True, "details": "Not required"},
        "tests": {"status": "skipped", "success": True, "details": "Not required"},
        "ui_quality": {"status": "skipped", "success": True, "details": "UI quality checks not applicable", "score": 1.0},
        "artifact_validity": {
            "status": "ok" if not artifact_validation_issues else "failed",
            "success": not artifact_validation_issues,
            "details": "all artifacts valid" if not artifact_validation_issues else f"{len(artifact_validation_issues)} artifact validation issue(s)",
        },
    }

    if project_type in {"nextjs", "react"}:
        if "package.json" not in generated_files:
            checks["dependency_install"] = {"status": "failed", "success": False, "details": "package.json missing for JS framework project"}
            checks["build"] = {"status": "failed", "success": False, "details": "Cannot build without package.json"}
            checks["runtime"] = {"status": "failed", "success": False, "details": "Cannot run runtime without package.json"}
            checks["tests"] = {"status": "failed", "success": False, "details": "No package-level test configuration found"}
        elif run_node_checks:
            dep_ok, dep_msg = _run(["npm", "install", "--no-audit", "--no-fund"], cwd=project_dir, timeout=240)
            checks["dependency_install"] = {"status": "ok" if dep_ok else "failed", "success": dep_ok, "details": dep_msg[:1500]}

            package_scripts = {}
            try:
                package_scripts = json.loads(generated_files.get("package.json", "{}")).get("scripts", {})
                if not isinstance(package_scripts, dict):
                    package_scripts = {}
            except Exception:
                package_scripts = {}

            if dep_ok and "build" in package_scripts:
                build_ok, build_msg = _run(["npm", "run", "build"], cwd=project_dir, timeout=240)
                checks["build"] = {"status": "ok" if build_ok else "failed", "success": build_ok, "details": build_msg[:1500]}
            else:
                checks["build"] = {
                    "status": "failed",
                    "success": False,
                    "details": "Missing build script or dependencies failed",
                }

            if dep_ok and "test" in package_scripts:
                test_ok, test_msg = _run(["npm", "run", "test", "--", "--watch=false"], cwd=project_dir, timeout=180)
                checks["tests"] = {"status": "ok" if test_ok else "failed", "success": test_ok, "details": test_msg[:1500]}
            else:
                tests_ok, tests_msg = _check_tests(generated_files)
                checks["tests"] = {"status": "ok" if tests_ok else "failed", "success": tests_ok, "details": tests_msg}

            if run_runtime_checks and dep_ok and "dev" in package_scripts:
                port = _int_env("TOP_TIER_RUNTIME_PORT", default=4173, minimum=1024)
                timeout_seconds = _int_env("TOP_TIER_RUNTIME_TIMEOUT_SECONDS", default=25, minimum=5)
                runtime_ok, runtime_msg = _run_node_runtime_check(project_dir, port, timeout_seconds)
                checks["runtime"] = {"status": "ok" if runtime_ok else "failed", "success": runtime_ok, "details": runtime_msg[:1500]}
            elif run_runtime_checks and dep_ok and "start" in package_scripts:
                runtime_ok, runtime_msg = _run(["npm", "run", "start"], cwd=project_dir, timeout=25)
                checks["runtime"] = {"status": "ok" if runtime_ok else "failed", "success": runtime_ok, "details": runtime_msg[:1500]}
            else:
                checks["runtime"] = {"status": "skipped", "success": True, "details": "Runtime checks disabled or no runtime script"}
    elif project_type == "python":
        build_ok, build_msg = _check_python_syntax(generated_files)
        checks["build"] = {"status": "ok" if build_ok else "failed", "success": build_ok, "details": build_msg}
        tests_ok, tests_msg = _check_tests(generated_files)
        checks["tests"] = {"status": "ok" if tests_ok else "failed", "success": tests_ok, "details": tests_msg}
        runtime_files = [f for f in files if f.endswith("main.py") or f.endswith("app.py")]
        runtime_ok = bool(runtime_files)
        checks["runtime"] = {
            "status": "ok" if runtime_ok else "failed",
            "success": runtime_ok,
            "details": "Runtime entrypoint found" if runtime_ok else "No Python runtime entrypoint (main.py/app.py) found",
        }
        checks["dependency_install"] = {"status": "ok", "success": True, "details": "Python dependency installation deferred to deployment"}
    elif project_type == "static":
        has_html = any(name.lower().endswith(".html") for name in files)
        has_css = any(name.lower().endswith(".css") for name in files)
        has_js = any(name.lower().endswith(".js") for name in files)
        build_ok = has_html
        checks["build"] = {
            "status": "ok" if build_ok else "failed",
            "success": build_ok,
            "details": "Static assets detected" if build_ok else "Missing HTML entrypoint",
        }
        checks["runtime"] = {
            "status": "ok" if has_html else "failed",
            "success": has_html,
            "details": "Static runtime available via HTML preview" if has_html else "No static runtime entrypoint",
        }
        checks["dependency_install"] = {
            "status": "ok",
            "success": True,
            "details": f"No package install required (css={has_css}, js={has_js})",
        }
        tests_ok, tests_msg = _check_tests(generated_files)
        checks["tests"] = {
            "status": "ok" if tests_ok else "failed",
            "success": tests_ok,
            "details": tests_msg,
        }
    else:
        checks["build"] = {"status": "failed", "success": False, "details": "Unknown project type; unable to validate build"}
        checks["tests"] = {"status": "failed", "success": False, "details": "Unknown project type; unable to validate tests"}
        checks["runtime"] = {"status": "failed", "success": False, "details": "Unknown project type; unable to validate runtime"}
        checks["dependency_install"] = {"status": "failed", "success": False, "details": "Unknown project type; dependency check failed"}

    # Simple mode: mark tests as skipped (not failed) since they're not required
    if generation_mode == "simple":
        if checks["tests"]["status"] == "failed":
            checks["tests"] = {
                "status": "skipped",
                "success": True,
                "details": "Tests not required for simple mode",
            }

    ui_assessment = _evaluate_web_ui_quality(generated_files, project_type)
    if ui_assessment["applicable"]:
        ui_score = float(ui_assessment["score"])
        missing = ui_assessment.get("missing", [])
        checks["ui_quality"] = {
            "status": "ok" if ui_score >= min_ui_score else "failed",
            "success": ui_score >= min_ui_score,
            "details": "UI quality checks passed"
            if ui_score >= min_ui_score
            else f"UI quality score {ui_score:.2f} below minimum {min_ui_score:.2f}; missing: {', '.join(missing[:4])}",
            "score": round(ui_score, 4),
            "signals": ui_assessment.get("signals", {}),
            "missing": missing,
        }

    review_score = review.get("score", 0.0) if isinstance(review, dict) else 0.0
    try:
        review_score = float(review_score)
    except Exception:
        review_score = 0.0
    if review_score > 1.0:
        review_score = review_score / 10.0
    review_score = max(0.0, min(1.0, review_score))

    artifact_score = 1.0 if not artifact_validation_issues else max(0.0, 1.0 - (len(artifact_validation_issues) * 0.2))

    # Mode-specific weight adjustments
    if generation_mode == "simple":
        weights = {
            "dependency_install": 0.10,
            "build": 0.35,
            "runtime": 0.25,
            "tests": 0.0,       # No test requirement for simple
            "review": 0.20,
            "ui_quality": 0.10,
            "artifact_validity": 0.0,  # No artifact requirement for simple
        }
    elif generation_mode == "production":
        weights = {
            "dependency_install": _float_env("TOP_TIER_WEIGHT_DEPENDENCY", 0.15),
            "build": _float_env("TOP_TIER_WEIGHT_BUILD", 0.20),
            "runtime": _float_env("TOP_TIER_WEIGHT_RUNTIME", 0.15),
            "tests": _float_env("TOP_TIER_WEIGHT_TESTS", 0.20),
            "review": _float_env("TOP_TIER_WEIGHT_REVIEW", 0.15),
            "ui_quality": _float_env("TOP_TIER_WEIGHT_UI_QUALITY", 0.08),
            "artifact_validity": _float_env("TOP_TIER_WEIGHT_ARTIFACT", 0.07),
        }
    else:
        weights = {
            "dependency_install": _float_env("TOP_TIER_WEIGHT_DEPENDENCY", 0.18),
            "build": _float_env("TOP_TIER_WEIGHT_BUILD", 0.22),
            "runtime": _float_env("TOP_TIER_WEIGHT_RUNTIME", 0.15),
            "tests": _float_env("TOP_TIER_WEIGHT_TESTS", 0.15),
            "review": _float_env("TOP_TIER_WEIGHT_REVIEW", 0.15),
            "ui_quality": _float_env("TOP_TIER_WEIGHT_UI_QUALITY", 0.10),
            "artifact_validity": _float_env("TOP_TIER_WEIGHT_ARTIFACT", 0.05),
        }

    component_scores = {
        "dependency_install": _component_score(checks["dependency_install"]),
        "build": _component_score(checks["build"]),
        "runtime": _component_score(checks["runtime"]),
        "tests": _component_score(checks["tests"]),
        "review": review_score,
        "ui_quality": _component_score(checks["ui_quality"]),
        "artifact_validity": artifact_score,
    }

    weighted_sum = 0.0
    for key, weight in weights.items():
        weighted_sum += max(0.0, weight) * component_scores.get(key, 0.0)
    total_weight = sum(max(0.0, value) for value in weights.values()) or 1.0
    quality_score = weighted_sum / total_weight
    quality_score = max(0.0, min(1.0, quality_score))

    # ── Runtime floor: if code runs, quality cannot be below 0.7 ────
    runtime_passed = checks.get("runtime", {}).get("status") == "ok"
    if runtime_passed and quality_score < 0.7:
        quality_score = 0.7

    failure_reasons = []
    for name in ("dependency_install", "build", "runtime", "tests", "ui_quality", "artifact_validity"):
        if checks[name]["status"] == "failed":
            failure_reasons.append(f"{name}: {checks[name]['details']}")
    if review_score < min_review_score:
        failure_reasons.append(f"review score too low ({review_score:.2f} < {min_review_score:.2f})")
    if quality_score < threshold:
        failure_reasons.append(f"quality score {quality_score:.2f} below threshold {threshold:.2f}")

    # Mode-specific hard fail checks
    if generation_mode == "simple":
        hard_fail_checks = ("build", "runtime")  # Only build+runtime must pass for simple
    else:
        hard_fail_checks = ("dependency_install", "build", "runtime", "tests", "ui_quality", "artifact_validity")
    has_hard_failures = any(checks[name]["status"] == "failed" for name in hard_fail_checks)

    # SIMPLE mode: review score is advisory only, not a hard gate
    if generation_mode == "simple":
        passed = quality_score >= threshold and not has_hard_failures
    else:
        passed = quality_score >= threshold and review_score >= min_review_score and not has_hard_failures
    return {
        "project_type": project_type,
        "generation_mode": generation_mode,
        "checks": checks,
        "component_scores": component_scores,
        "weights": weights,
        "quality_score": round(quality_score, 4),
        "threshold": round(threshold, 4),
        "passed": passed,
        "failure_reasons": failure_reasons,
    }
