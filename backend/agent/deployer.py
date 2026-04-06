"""
Deployment utilities for Vercel and Docker.
"""
from __future__ import annotations

import os
import subprocess


def _run(command: list[str], cwd: str | None = None, env: dict | None = None, timeout: int = 300):
    return subprocess.run(
        command,
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=timeout,
        env=env,
    )


def _ensure_cli(binary: str) -> tuple[bool, str]:
    try:
        res = _run([binary, "--version"], timeout=20)
        if res.returncode == 0:
            return True, (res.stdout or res.stderr).strip()
        return False, (res.stderr or res.stdout).strip() or f"{binary} not available"
    except FileNotFoundError:
        return False, f"{binary} CLI not found"
    except Exception as exc:
        return False, str(exc)


def deploy_to_vercel(
    project_path: str = "output",
    *,
    token: str = "",
) -> dict:
    """
    Deploys a directory to Vercel.
    Returns success flag and URL when available.
    """
    cli_ok, cli_msg = _ensure_cli("vercel")
    if not cli_ok:
        return {"success": False, "url": None, "message": cli_msg}

    if not os.path.isdir(project_path):
        return {"success": False, "url": None, "message": f"Project path not found: {project_path}"}

    command = ["vercel", "--yes", "--prod"]
    env = os.environ.copy()
    if token:
        command.extend(["--token", token])
        env["VERCEL_TOKEN"] = token

    try:
        res = _run(command, cwd=project_path, env=env, timeout=480)
        if res.returncode != 0:
            return {"success": False, "url": None, "message": (res.stderr or res.stdout).strip()}

        output = (res.stdout or "") + "\n" + (res.stderr or "")
        url = None
        for line in output.splitlines():
            line = line.strip()
            if line.startswith("https://"):
                url = line
                break
        return {
            "success": bool(url),
            "url": url,
            "message": "Deployment succeeded" if url else "Deployment finished, but URL was not detected.",
            "raw_output": output.strip(),
        }
    except subprocess.TimeoutExpired:
        return {"success": False, "url": None, "message": "Vercel deployment timed out"}
    except Exception as exc:
        return {"success": False, "url": None, "message": str(exc)}


def build_docker_image(
    project_path: str = "output",
    *,
    image_name: str = "autogenesis-generated:latest",
    push: bool = False,
) -> dict:
    """
    Build (and optionally push) a Docker image from the generated project.
    """
    cli_ok, cli_msg = _ensure_cli("docker")
    if not cli_ok:
        return {"success": False, "image": image_name, "message": cli_msg}

    if not os.path.isdir(project_path):
        return {"success": False, "image": image_name, "message": f"Project path not found: {project_path}"}

    dockerfile = os.path.join(project_path, "Dockerfile")
    if not os.path.exists(dockerfile):
        return {"success": False, "image": image_name, "message": "Dockerfile not found in project output"}

    try:
        build_res = _run(["docker", "build", "-t", image_name, "."], cwd=project_path, timeout=600)
        if build_res.returncode != 0:
            return {"success": False, "image": image_name, "message": (build_res.stderr or build_res.stdout).strip()}

        if push:
            push_res = _run(["docker", "push", image_name], timeout=600)
            if push_res.returncode != 0:
                return {
                    "success": False,
                    "image": image_name,
                    "message": f"Image built but push failed: {(push_res.stderr or push_res.stdout).strip()}",
                }

        return {"success": True, "image": image_name, "message": "Docker image built successfully"}
    except subprocess.TimeoutExpired:
        return {"success": False, "image": image_name, "message": "Docker build timed out"}
    except Exception as exc:
        return {"success": False, "image": image_name, "message": str(exc)}

