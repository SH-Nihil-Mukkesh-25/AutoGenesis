"""
Framework-aware live preview runtime manager.
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import threading
import time
from pathlib import Path

from .quality_gate import detect_project_type


PREVIEW_LOG_FILE = Path("storage/preview.log")
_PREVIEW_LOCK = threading.Lock()
_PREVIEW_PROCESS: subprocess.Popen | None = None
_PREVIEW_STATE = {
    "running": False,
    "project_type": "unknown",
    "project_path": "",
    "url": "",
    "port": 0,
    "message": "Preview not started",
    "started_at": "",
    "command": [],
}


def _int_env(name: str, default: int, minimum: int = 1) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except Exception:
        value = default
    return max(minimum, value)


def _bool_env(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _is_port_open(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex((host, port)) == 0


def _tail_log(limit_lines: int = 120) -> list[str]:
    if not PREVIEW_LOG_FILE.exists():
        return []
    try:
        lines = PREVIEW_LOG_FILE.read_text(encoding="utf-8", errors="ignore").splitlines()
        return lines[-max(1, limit_lines) :]
    except Exception:
        return []


def _list_project_files(project_path: Path) -> list[str]:
    files = []
    for path in project_path.rglob("*"):
        if path.is_file():
            files.append(str(path.relative_to(project_path)).replace("\\", "/"))
            if len(files) >= 4000:
                break
    return files


def _read_package_scripts(project_path: Path) -> dict:
    package_file = project_path / "package.json"
    if not package_file.exists():
        return {}
    try:
        payload = json.loads(package_file.read_text(encoding="utf-8"))
        scripts = payload.get("scripts", {})
        if isinstance(scripts, dict):
            return scripts
    except Exception:
        pass
    return {}


def _build_start_command(project_type: str, scripts: dict, port: int, project_path: Path | None = None) -> list[str] | None:
    """Build the start command based on project type."""
    # Node.js / React / Next.js
    if project_type in {"nextjs", "react", "node"}:
        if "dev" in scripts:
            return ["npm", "run", "dev", "--", "--host", "127.0.0.1", "--port", str(port)]
        if "start" in scripts:
            return ["npm", "run", "start", "--", "--host", "127.0.0.1", "--port", str(port)]
        return None

    # FastAPI
    if project_type == "fastapi":
        entry = "app:app"
        if project_path:
            for candidate in ["main.py", "app.py", "server.py"]:
                if (project_path / candidate).exists():
                    entry = f"{candidate.replace('.py', '')}:app"
                    break
        return ["python", "-m", "uvicorn", entry, "--host", "127.0.0.1", "--port", str(port)]

    # Flask
    if project_type == "flask":
        entry = "app.py"
        if project_path:
            for candidate in ["app.py", "main.py", "server.py"]:
                if (project_path / candidate).exists():
                    entry = candidate
                    break
        return ["python", entry]

    # Static HTML — use Python's built-in HTTP server
    if project_type == "static":
        return ["python", "-m", "http.server", str(port), "--bind", "127.0.0.1"]

    # Generic Python
    if project_type == "python":
        if project_path:
            for candidate in ["app.py", "main.py", "server.py"]:
                if (project_path / candidate).exists():
                    return ["python", candidate]
        return None

    return None


def _refresh_process_state() -> None:
    global _PREVIEW_PROCESS
    if _PREVIEW_PROCESS and _PREVIEW_PROCESS.poll() is not None:
        _PREVIEW_PROCESS = None
        _PREVIEW_STATE.update(
            {
                "running": False,
                "url": "",
                "message": "Preview process exited",
            }
        )


def detect_preview_type(project_path: str = "output") -> dict:
    path = Path(project_path).resolve()
    if not path.exists() or not path.is_dir():
        return {"project_type": "missing", "message": f"Project path not found: {path}"}
    files = _list_project_files(path)
    generated_files = {}
    package_file = path / "package.json"
    if package_file.exists():
        generated_files["package.json"] = package_file.read_text(encoding="utf-8", errors="ignore")
    project_type = detect_project_type(files, generated_files)
    return {"project_type": project_type, "files_count": len(files)}


def start_preview(project_path: str = "output") -> dict:
    global _PREVIEW_PROCESS
    with _PREVIEW_LOCK:
        _refresh_process_state()
        resolved = Path(project_path).resolve()
        if not resolved.exists() or not resolved.is_dir():
            return {"success": False, "status": "missing", "message": f"Project path not found: {resolved}"}

        files = _list_project_files(resolved)
        generated_files = {}
        package_file = resolved / "package.json"
        if package_file.exists():
            generated_files["package.json"] = package_file.read_text(encoding="utf-8", errors="ignore")
        project_type = detect_project_type(files, generated_files)

        if project_type == "static":
            # Static projects can now be served with Python http.server
            port = _int_env("PREVIEW_PORT", 4173, minimum=1024)
            start_cmd = _build_start_command("static", {}, port, resolved)
            if start_cmd:
                PREVIEW_LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
                PREVIEW_LOG_FILE.write_text("", encoding="utf-8")
                with PREVIEW_LOG_FILE.open("a", encoding="utf-8") as log_handle:
                    _PREVIEW_PROCESS = subprocess.Popen(
                        start_cmd, cwd=str(resolved),
                        stdout=log_handle, stderr=subprocess.STDOUT, text=True,
                    )
                timeout_seconds = _int_env("PREVIEW_START_TIMEOUT_SECONDS", 10, minimum=3)
                start_time = time.time()
                while time.time() - start_time < timeout_seconds:
                    if _PREVIEW_PROCESS.poll() is not None:
                        break
                    if _is_port_open("127.0.0.1", port):
                        url = f"http://127.0.0.1:{port}"
                        _PREVIEW_STATE.update({
                            "running": True, "project_type": "static",
                            "project_path": str(resolved), "url": url, "port": port,
                            "message": "Static preview server started",
                            "started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                            "command": start_cmd,
                        })
                        return {"success": True, "status": "running", **dict(_PREVIEW_STATE), "logs": _tail_log(40)}
                    time.sleep(0.3)
            _PREVIEW_STATE.update({
                "running": False, "project_type": "static",
                "project_path": str(resolved), "url": "", "port": 0,
                "message": "Static project detected; use built-in HTML preview.",
                "command": [],
            })
            return {"success": True, "status": "static", **dict(_PREVIEW_STATE), "logs": _tail_log(40)}

        # Python server projects (Flask, FastAPI)
        if project_type in {"fastapi", "flask", "python"}:
            port = _int_env("PREVIEW_PORT", 4173, minimum=1024)
            start_cmd = _build_start_command(project_type, {}, port, resolved)
            if not start_cmd:
                _PREVIEW_STATE.update({
                    "running": False, "project_type": project_type,
                    "project_path": str(resolved), "url": "", "port": 0,
                    "message": f"No entry point found for {project_type} project",
                    "command": [],
                })
                return {"success": False, "status": "missing_entrypoint", **dict(_PREVIEW_STATE), "logs": _tail_log(40)}

            # Install Python deps if requirements.txt exists
            req_file = resolved / "requirements.txt"
            if req_file.exists():
                PREVIEW_LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
                install_res = subprocess.run(
                    ["pip", "install", "-r", "requirements.txt", "--quiet"],
                    cwd=str(resolved), capture_output=True, text=True,
                    timeout=_int_env("PREVIEW_INSTALL_TIMEOUT_SECONDS", 120, minimum=15),
                )
                if install_res.returncode != 0:
                    _PREVIEW_STATE.update({
                        "running": False, "project_type": project_type,
                        "project_path": str(resolved), "url": "", "port": 0,
                        "message": "Python dependency install failed",
                        "command": ["pip", "install", "-r", "requirements.txt"],
                    })
                    return {"success": False, "status": "install_failed", **dict(_PREVIEW_STATE), "logs": _tail_log(120)}

            PREVIEW_LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
            PREVIEW_LOG_FILE.write_text("", encoding="utf-8")
            env = os.environ.copy()
            env["PORT"] = str(port)
            env["FLASK_RUN_PORT"] = str(port)

            with PREVIEW_LOG_FILE.open("a", encoding="utf-8") as log_handle:
                _PREVIEW_PROCESS = subprocess.Popen(
                    start_cmd, cwd=str(resolved),
                    stdout=log_handle, stderr=subprocess.STDOUT, text=True, env=env,
                )

            timeout_seconds = _int_env("PREVIEW_START_TIMEOUT_SECONDS", 20, minimum=5)
            start_time = time.time()
            while time.time() - start_time < timeout_seconds:
                if _PREVIEW_PROCESS.poll() is not None:
                    break
                if _is_port_open("127.0.0.1", port):
                    url = f"http://127.0.0.1:{port}"
                    _PREVIEW_STATE.update({
                        "running": True, "project_type": project_type,
                        "project_path": str(resolved), "url": url, "port": port,
                        "message": f"{project_type} preview server started",
                        "started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                        "command": start_cmd,
                    })
                    return {"success": True, "status": "running", **dict(_PREVIEW_STATE), "logs": _tail_log(120)}
                time.sleep(0.5)

            if _PREVIEW_PROCESS and _PREVIEW_PROCESS.poll() is None:
                _PREVIEW_PROCESS.terminate()
            _PREVIEW_PROCESS = None
            _PREVIEW_STATE.update({
                "running": False, "project_type": project_type,
                "project_path": str(resolved), "url": "", "port": port,
                "message": f"{project_type} server failed to start within timeout",
                "command": start_cmd,
            })
            return {"success": False, "status": "start_failed", **dict(_PREVIEW_STATE), "logs": _tail_log(120)}

        # Node.js projects
        if project_type not in {"nextjs", "react", "node"}:
            _PREVIEW_STATE.update({
                "running": False, "project_type": project_type,
                "project_path": str(resolved), "url": "", "port": 0,
                "message": f"Preview runtime not supported for project_type={project_type}",
                "command": [],
            })
            return {"success": False, "status": "unsupported", **dict(_PREVIEW_STATE), "logs": _tail_log(40)}

        scripts = _read_package_scripts(resolved)
        if "package.json" not in [f.lower() for f in files]:
            return {
                "success": False,
                "status": "misconfigured",
                "message": "package.json missing; cannot start framework runtime preview",
                "project_type": project_type,
            }

        if _PREVIEW_PROCESS and _PREVIEW_PROCESS.poll() is None:
            if _PREVIEW_STATE.get("project_path") == str(resolved):
                return {"success": True, "status": "running", **dict(_PREVIEW_STATE), "logs": _tail_log(80)}
            # Stop previous preview if project path changed.
            try:
                _PREVIEW_PROCESS.terminate()
                _PREVIEW_PROCESS.wait(timeout=5)
            except Exception:
                _PREVIEW_PROCESS.kill()
            _PREVIEW_PROCESS = None

        PREVIEW_LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        PREVIEW_LOG_FILE.write_text("", encoding="utf-8")

        if not _bool_env("PREVIEW_SKIP_INSTALL", default=False):
            install_cmd = ["npm", "install", "--no-audit", "--no-fund"]
            install_res = subprocess.run(
                install_cmd,
                cwd=str(resolved),
                capture_output=True,
                text=True,
                timeout=_int_env("PREVIEW_INSTALL_TIMEOUT_SECONDS", 240, minimum=30),
            )
            install_output = ((install_res.stdout or "") + "\n" + (install_res.stderr or "")).strip()
            if install_output:
                PREVIEW_LOG_FILE.write_text(install_output + "\n", encoding="utf-8")
            if install_res.returncode != 0:
                _PREVIEW_STATE.update(
                    {
                        "running": False,
                        "project_type": project_type,
                        "project_path": str(resolved),
                        "url": "",
                        "port": 0,
                        "message": "Dependency install failed",
                        "command": install_cmd,
                    }
                )
                return {"success": False, "status": "install_failed", **dict(_PREVIEW_STATE), "logs": _tail_log(120)}

        port = _int_env("PREVIEW_PORT", 4173, minimum=1024)
        start_cmd = _build_start_command(project_type, scripts, port, resolved)
        if not start_cmd:
            _PREVIEW_STATE.update(
                {
                    "running": False,
                    "project_type": project_type,
                    "project_path": str(resolved),
                    "url": "",
                    "port": 0,
                    "message": "No dev/start script available for preview",
                    "command": [],
                }
            )
            return {"success": False, "status": "missing_script", **dict(_PREVIEW_STATE), "logs": _tail_log(80)}

        with PREVIEW_LOG_FILE.open("a", encoding="utf-8") as log_handle:
            _PREVIEW_PROCESS = subprocess.Popen(
                start_cmd,
                cwd=str(resolved),
                stdout=log_handle,
                stderr=subprocess.STDOUT,
                text=True,
            )

        timeout_seconds = _int_env("PREVIEW_START_TIMEOUT_SECONDS", 30, minimum=5)
        start_time = time.time()
        while time.time() - start_time < timeout_seconds:
            if _PREVIEW_PROCESS.poll() is not None:
                break
            if _is_port_open("127.0.0.1", port):
                url = f"http://127.0.0.1:{port}"
                _PREVIEW_STATE.update(
                    {
                        "running": True,
                        "project_type": project_type,
                        "project_path": str(resolved),
                        "url": url,
                        "port": port,
                        "message": "Preview runtime started",
                        "started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                        "command": start_cmd,
                    }
                )
                return {"success": True, "status": "running", **dict(_PREVIEW_STATE), "logs": _tail_log(120)}
            time.sleep(0.5)

        if _PREVIEW_PROCESS and _PREVIEW_PROCESS.poll() is None:
            _PREVIEW_PROCESS.terminate()
            try:
                _PREVIEW_PROCESS.wait(timeout=5)
            except Exception:
                _PREVIEW_PROCESS.kill()
        _PREVIEW_PROCESS = None
        _PREVIEW_STATE.update(
            {
                "running": False,
                "project_type": project_type,
                "project_path": str(resolved),
                "url": "",
                "port": port,
                "message": "Preview server failed to start within timeout",
                "command": start_cmd,
            }
        )
        return {"success": False, "status": "start_failed", **dict(_PREVIEW_STATE), "logs": _tail_log(120)}


def stop_preview() -> dict:
    global _PREVIEW_PROCESS
    with _PREVIEW_LOCK:
        if _PREVIEW_PROCESS and _PREVIEW_PROCESS.poll() is None:
            _PREVIEW_PROCESS.terminate()
            try:
                _PREVIEW_PROCESS.wait(timeout=5)
            except Exception:
                _PREVIEW_PROCESS.kill()
        _PREVIEW_PROCESS = None
        _PREVIEW_STATE.update(
            {
                "running": False,
                "url": "",
                "port": 0,
                "message": "Preview stopped",
                "command": [],
            }
        )
        return {"success": True, "status": "stopped", **dict(_PREVIEW_STATE), "logs": _tail_log(60)}


def get_preview_status() -> dict:
    with _PREVIEW_LOCK:
        _refresh_process_state()
        status = dict(_PREVIEW_STATE)
        status["logs"] = _tail_log(120)
        return status
