from agent import agent as agent_module


def test_code_mode_returns_string_payload(monkeypatch):
    monkeypatch.setattr(agent_module, "MOCK_MODE", True)
    result = agent_module.run_agent("FILE TO CREATE: index.html", mode="code")
    assert "code" in result
    assert isinstance(result["code"], str)
