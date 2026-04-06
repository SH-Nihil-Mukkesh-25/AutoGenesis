from pathlib import Path


def test_required_integration_assets_exist():
    repo_root = Path(__file__).resolve().parents[1]
    required = [
        repo_root / "kestra" / "flows" / "summarize_memory.yaml",
        repo_root / "vercel.json",
        repo_root / ".coderabbit.yaml",
        repo_root / "backend" / "training" / "train_reasoner.py",
    ]
    for path in required:
        assert path.exists(), f"Missing required integration file: {path}"


def test_oumi_integration_module_exists():
    module_path = Path(__file__).resolve().parent / "oumi_rl.py"
    assert module_path.exists()
