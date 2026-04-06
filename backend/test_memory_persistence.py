from agent.memory import get_learning_context, read_memory, save_memory


def test_memory_prunes_to_configured_limit(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("MAX_MEMORY_ITEMS", "3")

    for index in range(5):
        save_memory(
            {
                "idea": f"Project {index}",
                "code_files": ["main.py"],
                "review": {"errors": [], "score": 9},
            }
        )

    memory = read_memory()
    assert len(memory) == 3
    assert memory[0]["idea"] == "Project 2"
    assert memory[-1]["idea"] == "Project 4"


def test_learning_context_uses_normalized_review_errors(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    save_memory(
        {
            "idea": "Build todo app",
            "code_files": ["main.py"],
            "review": {"issues": [{"message": "missing validation"}], "score": 5},
        }
    )

    context = get_learning_context("todo web app")
    assert "Lessons from similar prior projects:" in context
    assert "missing validation" in context
