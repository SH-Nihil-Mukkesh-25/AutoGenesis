from agent import reviewer


def test_normalize_review_result_maps_issues_to_errors():
    payload = {"has_errors": True, "issues": [{"line": 1, "message": "problem"}], "score": "8"}
    normalized = reviewer.normalize_review_result(payload)
    assert normalized["errors"] == normalized["issues"]
    assert normalized["has_errors"] is True
    assert normalized["score"] == 0.8
    assert normalized["score_10"] == 8.0


def test_review_code_falls_back_to_basic_analysis(monkeypatch):
    monkeypatch.setattr(reviewer, "run_agent", lambda *args, **kwargs: {"response": "not-json"})
    result = reviewer.review_code("def fn()\n    pass")
    assert "errors" in result
    assert "issues" in result
