from pathlib import Path

from agent.preview import detect_preview_type


def test_detect_preview_type_static(tmp_path: Path):
    project = tmp_path / "static"
    project.mkdir()
    (project / "index.html").write_text("<html></html>", encoding="utf-8")

    detected = detect_preview_type(str(project))
    assert detected["project_type"] == "static"


def test_detect_preview_type_nextjs(tmp_path: Path):
    project = tmp_path / "next"
    project.mkdir()
    (project / "package.json").write_text('{"dependencies":{"next":"14.0.0"}}', encoding="utf-8")
    (project / "next.config.ts").write_text("export default {}", encoding="utf-8")

    detected = detect_preview_type(str(project))
    assert detected["project_type"] == "nextjs"
