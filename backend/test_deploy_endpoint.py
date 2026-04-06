from pathlib import Path

from fastapi.testclient import TestClient

from api import app


client = TestClient(app)


def test_deploy_vercel_requires_token(monkeypatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "output").mkdir(parents=True, exist_ok=True)
    monkeypatch.delenv("VERCEL_TOKEN", raising=False)
    monkeypatch.setenv("VERCEL_ALLOW_INTERACTIVE", "false")

    response = client.post("/deploy", json={"target": "vercel", "project_path": "output"})
    assert response.status_code == 400
    assert "VERCEL_TOKEN" in response.json()["detail"]


def test_deploy_vercel_uses_real_deployer_result(monkeypatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "output").mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("VERCEL_TOKEN", "test-token")

    def fake_deploy_to_vercel(project_path: str, token: str):
        assert Path(project_path).name == "output"
        assert token == "test-token"
        return {"success": True, "url": "https://example.vercel.app", "message": "ok"}

    monkeypatch.setattr("agent.deployer.deploy_to_vercel", fake_deploy_to_vercel)
    response = client.post("/deploy", json={"target": "vercel", "project_path": "output"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["success"] is True
    assert payload["target"] == "vercel"
    assert payload["url"] == "https://example.vercel.app"


def test_deploy_docker_uses_real_builder_result(monkeypatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "output").mkdir(parents=True, exist_ok=True)

    def fake_build_docker_image(project_path: str, image_name: str, push: bool):
        assert Path(project_path).name == "output"
        assert image_name == "my-image:latest"
        assert push is False
        return {"success": True, "image": image_name, "message": "built"}

    monkeypatch.setattr("agent.deployer.build_docker_image", fake_build_docker_image)
    response = client.post(
        "/deploy",
        json={
            "target": "docker",
            "project_path": "output",
            "image_name": "my-image:latest",
            "push_image": False,
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["success"] is True
    assert payload["target"] == "docker"
    assert payload["image"] == "my-image:latest"


def test_deploy_rejects_external_project_path(monkeypatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("VERCEL_TOKEN", "test-token")

    outside_dir = tmp_path.parent
    response = client.post(
        "/deploy",
        json={"target": "vercel", "project_path": str(outside_dir)},
    )
    assert response.status_code == 400
    assert "within backend working directory" in response.json()["detail"]
