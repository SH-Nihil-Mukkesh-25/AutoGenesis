from pathlib import Path


def test_kestra_flow_contains_expected_metadata():
    repo_root = Path(__file__).resolve().parents[1]
    flow_path = repo_root / "kestra" / "flows" / "summarize_memory.yaml"
    content = flow_path.read_text(encoding="utf-8")
    assert "id: autogenesis-ai-summarizer" in content
    assert "namespace: company.autogenesis" in content


def test_tooling_configs_exist():
    repo_root = Path(__file__).resolve().parents[1]
    assert (repo_root / ".coderabbit.yaml").exists()
    assert (repo_root / ".clinerules").exists()
