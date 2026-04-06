from agent import kestra


class _FakeResponse:
    def __init__(self, status_code: int, payload: dict):
        self.status_code = status_code
        self._payload = payload
        self.content = b"{}"
        self.text = str(payload)

    def json(self):
        return self._payload


def test_trigger_memory_summary_success(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("KESTRA_ENABLED", "true")
    monkeypatch.setenv("KESTRA_API_URL", "http://kestra.local")
    monkeypatch.setenv("KESTRA_NAMESPACE", "company.autogenesis")
    monkeypatch.setenv("KESTRA_FLOW_ID", "autogenesis-ai-summarizer")

    monkeypatch.setattr(
        kestra.requests,
        "post",
        lambda *args, **kwargs: _FakeResponse(200, {"id": "exec-001"}),
    )

    result = kestra.trigger_memory_summary(reason="test")
    assert result["success"] is True
    status = kestra.get_kestra_status()
    assert status["runs"][0]["execution_id"] == "exec-001"


def test_fetch_execution_updates_status(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("KESTRA_ENABLED", "true")
    monkeypatch.setenv("KESTRA_API_URL", "http://kestra.local")
    monkeypatch.setenv("KESTRA_NAMESPACE", "company.autogenesis")
    monkeypatch.setenv("KESTRA_FLOW_ID", "autogenesis-ai-summarizer")

    monkeypatch.setattr(
        kestra.requests,
        "post",
        lambda *args, **kwargs: _FakeResponse(200, {"id": "exec-002"}),
    )
    kestra.trigger_memory_summary(reason="test")

    monkeypatch.setattr(
        kestra.requests,
        "get",
        lambda *args, **kwargs: _FakeResponse(200, {"id": "exec-002", "state": {"current": "SUCCESS"}}),
    )
    fetched = kestra.fetch_execution("exec-002")
    assert fetched["success"] is True
    assert fetched["status"] == "success"
