import pytest

from agent import agent as agent_module


def test_run_agent_raises_when_no_provider_and_fallback_disabled(monkeypatch):
    monkeypatch.setattr(agent_module, "MOCK_MODE", False)
    monkeypatch.setattr(agent_module, "ENABLE_PRELOADED_DEMOS", False)
    monkeypatch.setattr(agent_module, "ALLOW_MOCK_FALLBACK", False)
    monkeypatch.setattr(agent_module, "USE_GEMINI", False)
    monkeypatch.setattr(agent_module, "USE_GROQ", False)
    monkeypatch.setattr(agent_module, "USE_CCAPI", False)

    with pytest.raises(agent_module.GenerationFailed):
        agent_module.run_agent("Build demo", mode="plan")
