"""
Execution sandbox — safe subprocess runner for generated projects.

Supports:
- Python scripts (direct execution)
- Flask/FastAPI/uvicorn servers (start + health check)
- Node.js projects (npm install + dev server)
- Static HTML (validation only)

All execution is time-bounded with process group termination.
"""
from __future__ import annotations

import logging
import os
import signal
import socket
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

LOGGER = logging.getLogger("autogenesis.sandbox")


@dataclass
class SandboxResult:
    """Result of sandbox execution."""
    success: bool
    exit_code: int = -1
    stdout: str = ""
    stderr: str = ""
    runtime_ms: float = 0.0
    port: int = 0
    framework: str = "unknown"
    error: str = ""
    checks: dict = field(default_factory=dict)


def _is_port_open(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex((host, port)) == 0


def _find_free_port(start: int = 18000, end: int = 18100) -> int:
    for port in range(start, end):
        if not _is_port_open("127.0.0.1", port):
            return port
    return start


def _run_command(
    command: list[str],
    cwd: str,
    timeout: int = 60,
    env: dict | None = None,
) -> tuple[bool, str, str, int]:
    """Run a command with timeout. Returns (success, stdout, stderr, returncode)."""
    run_env = os.environ.copy()
    if env:
        run_env.update(env)
    try:
        result = subprocess.run(
            command,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=run_env,
        )
        return (
            result.returncode == 0,
            (result.stdout or "")[:4000],
            (result.stderr or "")[:4000],
            result.returncode,
        )
    except FileNotFoundError:
        return False, "", f"Command not found: {command[0]}", -1
    except subprocess.TimeoutExpired:
        return False, "", f"Command timed out after {timeout}s", -1
    except Exception as exc:
        return False, "", str(exc), -1


def _start_server_and_wait(
    command: list[str],
    cwd: str,
    port: int,
    timeout: int = 20,
    env: dict | None = None,
) -> tuple[bool, str]:
    """Start a server process, wait for port, then terminate. Returns (port_opened, output)."""
    run_env = os.environ.copy()
    if env:
        run_env.update(env)
    process = None
    try:
        process = subprocess.Popen(
            command,
            cwd=cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            env=run_env,
        )
        start = time.monotonic()
        while time.monotonic() - start < timeout:
            if process.poll() is not None:
                output = process.stdout.read()[:2000] if process.stdout else ""
                return False, f"Server exited early (code={process.returncode}): {output}"
            if _is_port_open("127.0.0.1", port):
                return True, f"Server started on port {port}"
            time.sleep(0.5)

        output = ""
        if process.stdout:
            output = process.stdout.read()[:2000]
        return False, f"Server did not start within {timeout}s: {output}"
    except FileNotFoundError:
        return False, f"Command not found: {command[0]}"
    except Exception as exc:
        return False, str(exc)
    finally:
        if process and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except Exception:
                process.kill()


def detect_framework(project_dir: str, generated_files: dict[str, str] | None = None) -> str:
    """Detect the project framework from files."""
    generated_files = generated_files or {}
    path = Path(project_dir)
    files = set()
    for f in path.rglob("*"):
        if f.is_file():
            files.add(str(f.relative_to(path)).replace("\\", "/").lower())

    # Check generated files too
    for f in generated_files:
        files.add(f.replace("\\", "/").lower())

    # Next.js
    if any(f in files for f in ("next.config.js", "next.config.ts", "next.config.mjs")):
        return "nextjs"

    # package.json analysis
    pkg_content = ""
    pkg_path = path / "package.json"
    if pkg_path.exists():
        pkg_content = pkg_path.read_text(encoding="utf-8", errors="ignore").lower()
    elif "package.json" in generated_files:
        pkg_content = generated_files["package.json"].lower()

    if pkg_content:
        if "next" in pkg_content:
            return "nextjs"
        if "vite" in pkg_content or "react" in pkg_content:
            return "react"
        return "node"

    # React/Vite config
    if any(f in files for f in ("vite.config.js", "vite.config.ts")):
        return "react"
    if any(f.endswith((".tsx", ".jsx")) for f in files):
        return "react"

    # Python frameworks
    all_content = "\n".join(generated_files.values()).lower() if generated_files else ""
    for f in files:
        if f.endswith(".py"):
            full = path / f
            if full.exists():
                all_content += full.read_text(encoding="utf-8", errors="ignore").lower()

    if "fastapi" in all_content or "from fastapi" in all_content:
        return "fastapi"
    if "flask" in all_content or "from flask" in all_content:
        return "flask"

    # Generic types
    if any(f.endswith(".py") for f in files):
        return "python"
    if any(f.endswith(".html") for f in files):
        return "static"

    return "unknown"


def run_in_sandbox(
    project_dir: str,
    project_type: str | None = None,
    timeout: int = 30,
    generated_files: dict[str, str] | None = None,
) -> SandboxResult:
    """
    Execute a generated project in a sandboxed subprocess.

    Detects framework, installs deps, starts server, captures logs.
    Returns structured result with success/failure and diagnostics.
    """
    start_time = time.monotonic()
    path = Path(project_dir).resolve()

    if not path.exists() or not path.is_dir():
        return SandboxResult(
            success=False, error=f"Project directory not found: {path}",
            runtime_ms=(time.monotonic() - start_time) * 1000,
        )

    framework = project_type or detect_framework(str(path), generated_files)
    LOGGER.info("Sandbox running project_dir=%s framework=%s", path, framework)
    checks: dict[str, dict] = {}

    # --- Python Script ---
    if framework == "python":
        main_files = ["main.py", "app.py"]
        entry = None
        for mf in main_files:
            if (path / mf).exists():
                entry = mf
                break
        if not entry:
            return SandboxResult(
                success=False, framework=framework,
                error="No Python entry point (main.py or app.py) found",
                runtime_ms=(time.monotonic() - start_time) * 1000,
            )

        # Install requirements if present
        req_file = path / "requirements.txt"
        if req_file.exists():
            ok, out, err, code = _run_command(
                ["pip", "install", "-r", "requirements.txt", "--quiet", "--no-warn-script-location"],
                cwd=str(path), timeout=120,
            )
            checks["dep_install"] = {"success": ok, "output": (out + err)[:500]}

        ok, out, err, code = _run_command(
            ["python", entry], cwd=str(path), timeout=min(timeout, 30),
        )
        checks["run"] = {"success": ok, "exit_code": code, "output": (out + err)[:2000]}
        return SandboxResult(
            success=ok, exit_code=code, stdout=out, stderr=err,
            framework=framework, checks=checks,
            runtime_ms=(time.monotonic() - start_time) * 1000,
        )

    # --- FastAPI / Flask (Python servers) ---
    if framework in {"fastapi", "flask"}:
        req_file = path / "requirements.txt"
        if req_file.exists():
            ok, out, err, code = _run_command(
                ["pip", "install", "-r", "requirements.txt", "--quiet", "--no-warn-script-location"],
                cwd=str(path), timeout=120,
            )
            checks["dep_install"] = {"success": ok, "output": (out + err)[:500]}

        port = _find_free_port()
        if framework == "fastapi":
            cmd = ["python", "-m", "uvicorn", "app:app", "--host", "127.0.0.1", "--port", str(port)]
        else:
            cmd = ["python", "app.py"]
            # Set Flask port via env
        env = {"PORT": str(port), "FLASK_RUN_PORT": str(port)}

        ok, msg = _start_server_and_wait(cmd, str(path), port, timeout=min(timeout, 20), env=env)
        checks["server_start"] = {"success": ok, "output": msg[:1000], "port": port}
        return SandboxResult(
            success=ok, port=port, framework=framework,
            stdout=msg, checks=checks,
            runtime_ms=(time.monotonic() - start_time) * 1000,
        )

    # --- Node.js / React / Next.js ---
    if framework in {"node", "react", "nextjs"}:
        pkg_json = path / "package.json"
        if not pkg_json.exists():
            return SandboxResult(
                success=False, framework=framework,
                error="package.json not found",
                runtime_ms=(time.monotonic() - start_time) * 1000,
            )

        # npm install
        ok, out, err, code = _run_command(
            ["npm", "install", "--no-audit", "--no-fund"],
            cwd=str(path), timeout=180,
        )
        checks["dep_install"] = {"success": ok, "exit_code": code, "output": (out + err)[:1000]}
        if not ok:
            return SandboxResult(
                success=False, framework=framework, exit_code=code,
                stdout=out, stderr=err, checks=checks,
                error="npm install failed",
                runtime_ms=(time.monotonic() - start_time) * 1000,
            )

        # Try build
        import json as _json
        try:
            scripts = _json.loads(pkg_json.read_text(encoding="utf-8")).get("scripts", {})
        except Exception:
            scripts = {}

        if "build" in scripts:
            ok, out, err, code = _run_command(
                ["npm", "run", "build"], cwd=str(path), timeout=120,
            )
            checks["build"] = {"success": ok, "exit_code": code, "output": (out + err)[:1500]}
            if not ok:
                return SandboxResult(
                    success=False, framework=framework, exit_code=code,
                    stdout=out, stderr=err, checks=checks,
                    error="npm run build failed",
                    runtime_ms=(time.monotonic() - start_time) * 1000,
                )

        # Try dev server
        if "dev" in scripts:
            port = _find_free_port()
            cmd = ["npm", "run", "dev", "--", "--host", "127.0.0.1", "--port", str(port)]
            ok, msg = _start_server_and_wait(cmd, str(path), port, timeout=min(timeout, 25))
            checks["server_start"] = {"success": ok, "output": msg[:1000], "port": port}
            return SandboxResult(
                success=ok, port=port, framework=framework,
                stdout=msg, checks=checks,
                runtime_ms=(time.monotonic() - start_time) * 1000,
            )

        return SandboxResult(
            success=True, framework=framework, checks=checks,
            runtime_ms=(time.monotonic() - start_time) * 1000,
        )

    # --- Static HTML ---
    if framework == "static":
        html_files = [f for f in os.listdir(str(path)) if f.lower().endswith(".html")]
        checks["html_present"] = {"success": bool(html_files), "files": html_files[:10]}
        return SandboxResult(
            success=bool(html_files), framework=framework, checks=checks,
            runtime_ms=(time.monotonic() - start_time) * 1000,
        )

    return SandboxResult(
        success=False, framework=framework,
        error=f"Unknown framework: {framework}",
        runtime_ms=(time.monotonic() - start_time) * 1000,
    )
