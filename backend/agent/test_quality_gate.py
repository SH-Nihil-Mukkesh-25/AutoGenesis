from agent.quality_gate import evaluate_quality_gate


def test_quality_gate_rejects_when_tests_missing(tmp_path):
    output_dir = tmp_path / "output"
    output_dir.mkdir()
    generated_files = {
        "index.html": "<html><body>hi</body></html>",
        "styles.css": "body { margin: 0; }",
    }
    result = evaluate_quality_gate(
        output_dir=str(output_dir),
        generated_files=generated_files,
        review={"score": 0.95, "issues": []},
        artifact_validation_issues=[],
        threshold=0.85,
    )
    assert result["passed"] is False
    assert any("tests" in reason for reason in result["failure_reasons"])


def _high_quality_static_files() -> dict[str, str]:
    return {
        "index.html": """<!doctype html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Dashboard</title>
  <link rel="stylesheet" href="styles.css" />
</head>
<body>
  <main class="app-shell" role="main">
    <header><h1>Live KPI Dashboard</h1></header>
    <section aria-live="polite">
      <label for="filter">Filter</label>
      <input id="filter" />
      <button id="refresh">Refresh</button>
      <ul id="rows"></ul>
    </section>
  </main>
  <script src="main.js"></script>
</body>
</html>""",
        "styles.css": """:root {
  --bg: #070b12;
  --panel: #111a2a;
  --text: #e6edf7;
  --accent: #2dd4bf;
}
body {
  margin: 0;
  color: var(--text);
  background: radial-gradient(circle at top, #0f1a33, var(--bg));
}
.app-shell {
  max-width: 960px;
  margin: 0 auto;
  padding: 2rem;
  display: grid;
  gap: 1rem;
}
button {
  background: var(--accent);
  box-shadow: 0 8px 24px rgba(45, 212, 191, 0.28);
  transition: transform 150ms ease, filter 150ms ease;
}
button:hover { transform: translateY(-1px); }
button:focus-visible { outline: 2px solid #fff; }
@media (max-width: 700px) {
  .app-shell { padding: clamp(1rem, 4vw, 1.5rem); }
}
""",
        "main.js": """const rows = [
  { label: "Latency", value: 142 },
  { label: "Throughput", value: 940 },
];
const list = document.getElementById("rows");
function render(items) {
  list.innerHTML = items.map((item) => `<li>${item.label}: ${item.value}</li>`).join("");
}
document.getElementById("refresh").addEventListener("click", () => render(rows));
render(rows);
""",
        "test_ui.js": "test('renders rows', () => expect(true).toBe(true));",
    }


def test_quality_gate_passes_for_high_quality_static_project_with_tests(tmp_path):
    output_dir = tmp_path / "output"
    output_dir.mkdir()
    generated_files = _high_quality_static_files()
    result = evaluate_quality_gate(
        output_dir=str(output_dir),
        generated_files=generated_files,
        review={"score": 0.9, "issues": []},
        artifact_validation_issues=[],
        threshold=0.85,
    )
    assert result["passed"] is True
    assert result["quality_score"] >= 0.85


def test_quality_gate_rejects_low_ui_quality_for_static_project(tmp_path):
    output_dir = tmp_path / "output"
    output_dir.mkdir()
    generated_files = {
        "index.html": "<html><body><h1>Calculator</h1></body></html>",
        "styles.css": "body { margin: 0; }",
        "main.js": "console.log('ok');",
        "test_ui.js": "test('ui', () => expect(true).toBe(true));",
    }
    result = evaluate_quality_gate(
        output_dir=str(output_dir),
        generated_files=generated_files,
        review={"score": 0.95, "issues": []},
        artifact_validation_issues=[],
        threshold=0.85,
    )
    assert result["passed"] is False
    assert result["checks"]["ui_quality"]["status"] == "failed"
    assert any("ui_quality" in reason for reason in result["failure_reasons"])


def test_quality_gate_rejects_when_review_score_below_minimum(tmp_path):
    output_dir = tmp_path / "output"
    output_dir.mkdir()
    generated_files = _high_quality_static_files()
    result = evaluate_quality_gate(
        output_dir=str(output_dir),
        generated_files=generated_files,
        review={"score": 0.5, "issues": []},
        artifact_validation_issues=[],
        threshold=0.6,
    )
    assert result["passed"] is False
    assert any("review score too low" in reason for reason in result["failure_reasons"])
