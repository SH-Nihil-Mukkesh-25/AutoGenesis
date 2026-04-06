from agent import coder
import pytest


def test_generate_file_cleans_markdown_wrappers(monkeypatch):
    monkeypatch.setattr(coder, "run_agent", lambda *args, **kwargs: {"code": "```python\nprint('ok')\n```"})
    result = coder.generate_file("Build script", "main.py")
    assert "```" not in result
    assert "print('ok')" in result


def test_generate_file_raises_when_output_is_empty_and_fallback_disabled(monkeypatch):
    monkeypatch.delenv("ALLOW_TEMPLATE_FALLBACK", raising=False)
    monkeypatch.setattr(coder, "run_agent", lambda *args, **kwargs: {"code": ""})
    with pytest.raises(Exception):
        coder.generate_file("Build script", "main.py")


def test_generate_file_can_use_template_when_fallback_enabled(monkeypatch):
    monkeypatch.setenv("ALLOW_TEMPLATE_FALLBACK", "true")
    monkeypatch.setattr(coder, "run_agent", lambda *args, **kwargs: {"code": ""})
    result = coder.generate_file("Build script", "main.py")
    assert "def main" in result
