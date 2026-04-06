from agent import agents


def test_provider_map_defaults(monkeypatch):
    monkeypatch.delenv("AGENT_PROVIDER_MAP", raising=False)
    monkeypatch.delenv("AGENT_PROVIDER_ARCHITECT", raising=False)
    monkeypatch.delenv("AGENT_PROVIDER_CODER", raising=False)
    monkeypatch.delenv("AGENT_PROVIDER_REVIEWER", raising=False)
    monkeypatch.delenv("AGENT_PROVIDER_DEVOPS", raising=False)

    resolved = agents.get_agent_provider_map()
    assert resolved["architect"] == "gemini"
    assert resolved["coder"] == "gemini"
    assert resolved["reviewer"] == "gemini"
    assert resolved["devops"] == "gemini"


def test_provider_map_env_overrides(monkeypatch):
    monkeypatch.setenv("AGENT_PROVIDER_MAP", '{"architect":"groq","coder":"gemini"}')
    monkeypatch.setenv("AGENT_PROVIDER_DEVOPS", "gemini")

    resolved = agents.get_agent_provider_map()
    assert resolved["architect"] == "groq"
    assert resolved["coder"] == "gemini"
    assert resolved["reviewer"] == "gemini"
    assert resolved["devops"] == "gemini"
