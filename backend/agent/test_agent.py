from agent import agent as agent_module


def test_run_agent_returns_mock_plan_when_mock_mode_enabled(monkeypatch):
    monkeypatch.setattr(agent_module, "MOCK_MODE", True)
    monkeypatch.setattr(agent_module, "ENABLE_PRELOADED_DEMOS", False)

    result = agent_module.run_agent("Build a todo app", mode="plan")
    assert isinstance(result, dict)
    assert "files" in result
    assert isinstance(result["files"], list)


def test_run_agent_honors_provider_fallback_order(monkeypatch):
    calls = []

    def fake_gemini(prompt_text: str, mode: str) -> dict:
        calls.append("gemini")
        return {"error": "temporary failure"}

    def fake_groq(prompt_text: str, mode: str) -> dict:
        calls.append("groq")
        return {"response": "ok"}

    monkeypatch.setattr(agent_module, "MOCK_MODE", False)
    monkeypatch.setattr(agent_module, "ENABLE_PRELOADED_DEMOS", False)
    monkeypatch.setattr(agent_module, "ALLOW_MOCK_FALLBACK", True)
    monkeypatch.setattr(agent_module, "USE_GEMINI", True)
    monkeypatch.setattr(agent_module, "USE_GROQ", True)
    monkeypatch.setattr(agent_module, "USE_CCAPI", False)
    monkeypatch.setattr(agent_module, "gemini_request", fake_gemini)
    monkeypatch.setattr(agent_module, "groq_request", fake_groq)

    result = agent_module.run_agent("ping", mode="optimize", preferred_provider="gemini")
    assert result["response"] == "ok"
    assert calls == ["gemini", "groq"]


def test_run_agent_forces_gemini_fallback_when_groq_rate_limited(monkeypatch):
    calls = []

    def fake_groq(prompt_text: str, mode: str) -> dict:
        calls.append("groq")
        return {"error": "429 rate limit", "_rate_limited": True}

    def fake_gemini(prompt_text: str, mode: str) -> dict:
        calls.append("gemini")
        return {"response": "gemini-ok"}

    monkeypatch.setattr(agent_module, "MOCK_MODE", False)
    monkeypatch.setattr(agent_module, "ENABLE_PRELOADED_DEMOS", False)
    monkeypatch.setattr(agent_module, "ALLOW_MOCK_FALLBACK", True)
    monkeypatch.setattr(agent_module, "USE_GEMINI", True)
    monkeypatch.setattr(agent_module, "USE_GROQ", True)
    monkeypatch.setattr(agent_module, "USE_CCAPI", False)
    monkeypatch.setattr(agent_module, "groq_request", fake_groq)
    monkeypatch.setattr(agent_module, "gemini_request", fake_gemini)
    monkeypatch.setattr(agent_module, "_provider_cooldown_until", {"gemini": 9999999999.0, "groq": 0.0, "ccapi": 0.0})

    result = agent_module.run_agent("ping", mode="code", preferred_provider="groq")
    assert result["response"] == "gemini-ok"
    assert calls == ["groq", "gemini"]
