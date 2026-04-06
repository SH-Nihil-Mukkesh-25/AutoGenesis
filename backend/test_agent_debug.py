from agent import agent as agent_module


def test_status_provider_resolves_to_mock_when_disabled(monkeypatch):
    monkeypatch.setattr(agent_module, "MOCK_MODE", False)
    monkeypatch.setattr(agent_module, "USE_GEMINI", False)
    monkeypatch.setattr(agent_module, "USE_GROQ", False)
    assert agent_module.get_active_provider() == "mock"


def test_mock_response_code_mode_returns_code_payload():
    payload = agent_module.mock_response("Build hello world", mode="code")
    assert "code" in payload
    assert isinstance(payload["code"], str)
