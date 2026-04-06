"""
Code Generator Module - High quality, language-aware code generation.
"""
from .agent import GenerationFailed, run_agent
import os

# File extension to language mapping
LANG_MAP = {
    ".py": {"name": "Python", "comment": "#"},
    ".js": {"name": "JavaScript", "comment": "//"},
    ".ts": {"name": "TypeScript", "comment": "//"},
    ".tsx": {"name": "TypeScript React", "comment": "//"},
    ".jsx": {"name": "JavaScript React", "comment": "//"},
    ".html": {"name": "HTML", "comment": "<!--"},
    ".css": {"name": "CSS", "comment": "/*"},
    ".json": {"name": "JSON", "comment": None},
    ".md": {"name": "Markdown", "comment": None},
    ".sql": {"name": "SQL", "comment": "--"},
    ".sh": {"name": "Bash", "comment": "#"},
    ".yaml": {"name": "YAML", "comment": "#"},
    ".yml": {"name": "YAML", "comment": "#"},
}

# ── Mode-based file type enforcement ─────────────────────────────────
_SIMPLE_EXTENSIONS = {".html", ".css", ".js", ".json", ".md", ".txt", ".svg"}
_STANDARD_EXTENSIONS = {
    ".html", ".css", ".js", ".jsx", ".ts", ".tsx", ".json", ".md",
    ".py", ".yaml", ".yml", ".toml", ".cfg", ".ini", ".env",
    ".sql", ".sh", ".svg", ".txt",
}
# production allows everything

_INFRA_FILENAMES = {
    "dockerfile", "docker-compose.yml", "docker-compose.yaml",
    "jenkinsfile", ".gitlab-ci.yml",
}
_INFRA_PATH_PATTERNS = {
    ".github/", "k8s/", "kubernetes/", "terraform/", "helm/",
}


def _is_file_allowed(filename: str, generation_mode: str) -> bool:
    """Check if a file is allowed for the current generation mode."""
    ext = os.path.splitext(filename)[1].lower()
    basename = os.path.basename(filename).lower()
    lower_path = filename.lower().replace("\\", "/")

    # Block infra files in non-production modes
    if generation_mode != "production":
        if basename in _INFRA_FILENAMES:
            return False
        if any(pat in lower_path for pat in _INFRA_PATH_PATTERNS):
            return False

    # Extension allow-list for simple mode
    if generation_mode == "simple":
        return ext in _SIMPLE_EXTENSIONS
    if generation_mode == "standard":
        return ext in _STANDARD_EXTENSIONS
    return True  # production allows all

def get_language_info(filename: str) -> dict:
    """Get language info based on file extension."""
    ext = os.path.splitext(filename)[1].lower()
    return LANG_MAP.get(ext, {"name": "Python", "comment": "#"})

def generate_file(
    idea: str,
    filename: str = "main.py",
    preferred_provider: str | None = None,
    generation_mode: str = "standard",
) -> str:
    """
    Generates high-quality, language-appropriate code.
    """
    lang = get_language_info(filename)
    lang_name = lang["name"]

    # ── Mode-based file type enforcement ──────────────────────────
    if not _is_file_allowed(filename, generation_mode):
        import logging
        logging.getLogger("autogenesis.coder").warning(
            "file %s blocked by mode=%s file-type policy", filename, generation_mode
        )
        raise GenerationFailed(
            f"File '{filename}' is not allowed in {generation_mode} mode"
        )

    # Mode-specific coding constraints
    mode_constraint = ""
    if generation_mode == "simple":
        mode_constraint = """
MODE: SIMPLE — This is a simple project. Follow these HARD RULES:
- Focus on CORRECTNESS above all else. The code must work immediately.
- Keep the code clean, minimal, and directly runnable.
- Do NOT generate Dockerfiles, CI/CD configs, Kubernetes manifests, or Terraform files.
- Do NOT add unnecessary dependencies or complex build tooling.
- Write complete, functional code — no placeholders or stubs.
"""
    elif generation_mode == "production":
        mode_constraint = """
MODE: PRODUCTION — This is a production-grade project.
- Include proper error handling, input validation, and security measures.
- Follow enterprise coding standards and patterns.
- Include proper configuration management.
"""

    prompt = f"""You are an elite, world-class {lang_name} engineer and an expert product-minded UI builder. Generate production-ready, state-of-the-art code.

PROJECT IDEA: {idea}

FILE TO CREATE: {filename}
LANGUAGE: {lang_name}
{mode_constraint}

CRITICAL RULES:
1. Generate ONLY valid {lang_name} code for {filename}
2. Do NOT mix languages (no Python in HTML, no HTML in Python, etc.)
3. Include proper imports/dependencies at the top
4. Add clear comments explaining complex logic
5. Follow the strictest best practices for {lang_name}
6. Make the code complete, highly robust, and runnable
7. Handle errors gracefully and appropriately
8. Avoid hardcoded business/runtime values; use config/state/env/constants modules where appropriate
9. Make behavior data-driven and dynamic (derive UI/content from state, not static literals)
10. Keep code extremely maintainable and modular
11. CRITICAL UI REQUIREMENTS: For all UI work, you MUST produce polished, visually stunning, premium interfaces.
    - Avoid basic colors and raw, unstyled HTML components.
    - You MUST use visually appealing color gradients (e.g., from-indigo-500 to-purple-600) and dark themes by default.
    - You MUST NOT emit barebones HTML. You MUST explicitly link the generated CSS/JS files.
    - If generating HTML, you MUST include Tailwind CSS via CDN: `<script src="https://cdn.tailwindcss.com"></script>`.
    - If generating HTML, you MUST include a modern Google Font (e.g., Inter, Roboto, or Outfit) and apply it to the body.
    - If icons are needed, use a CDN for an icon library like Phosphor Icons or FontAwesome, or embed inline SVGs.
    - Provide extremely comprehensive, detailed CSS with modern layout grids, smooth micro-animations, glassmorphism (backdrop-blur), engaging hover states, and meaningful transitions.
    - Ensure pixel-perfect responsive behavior across mobile, tablet, and desktop views.
    - NEVER produce a basic, minimal-viable-product UI. WOW the user at first glance.
    - NEVER use placeholders like `// implementation`. Write the entire functional logic.

{"For HTML: Use proper DOCTYPE, semantic tags, and strictly link CSS properly." if lang_name == "HTML" else ""}
{"For JavaScript: Use modern ES6+ syntax, proper async patterns, and optimal DOM manipulation." if "JavaScript" in lang_name else ""}
{"For Python: Use proper typing, rigorous error handling, docstrings, and clean modular logic." if lang_name == "Python" else ""}
{"For CSS: Use a thorough CSS reset, modern properties (Vars, Flexbox, Grid), smooth transitions, elegant drop-shadows, and responsive clamp() utilities." if lang_name == "CSS" else ""}
{"For UI files (.html/.css/.js/.tsx/.jsx): Enforce semantic structure, extensive structural/design tokens, fluid responsive rules, visual depth (subtle gradients/glassmorphism/shadows), polished interaction states, and accessibility best practices." if lang_name in ['HTML', 'CSS', 'JavaScript', 'TypeScript React', 'JavaScript React'] else ""}

Return ONLY the pristine {lang_name} code. No markdown fences whatsoever, no explanations, no generic filler."""

    result = run_agent(prompt, mode="code", preferred_provider=preferred_provider)
    
    code = ""
    if "code" in result:
        code = result["code"]
    elif "response" in result:
        code = result["response"]
    
    # Clean up any markdown artifacts
    cleaned = clean_code(code, lang_name)
    if cleaned and len(cleaned.strip()) >= 5:
        return cleaned

    allow_fallback = os.getenv("ALLOW_TEMPLATE_FALLBACK", "false").strip().lower() in {"1", "true", "yes", "on"}
    if allow_fallback:
        return get_template(lang_name)
    raise GenerationFailed(f"Empty/invalid code generated for {filename}")

def clean_code(code: str, language: str) -> str:
    """Remove markdown artifacts, prompts, and clean the code."""
    import re
    
    # First try to extract from markdown code block
    if "```" in code:
        match = re.search(r'```\w*\n([\s\S]*?)```', code)
        if match:
            code = match.group(1)
        else:
            # Fallback: remove code fence lines
            lines = code.split("\n")
            code = "\n".join(l for l in lines if not l.strip().startswith("```"))
    
    lines = code.strip().split("\n")
    cleaned = []
    
    # Lines that indicate prompt leakage (skip these)
    skip_patterns = [
        "# Idea:",
        "# Autogenesis Generated",
        "# PROJECT:",
        "# FILE TO CREATE:",
        "# LANGUAGE:",
        "# CRITICAL RULES:",
        "You are an expert",
        "Generate production-ready",
        "Return ONLY",
    ]
    
    for line in lines:
        # Skip lines that look like prompts
        skip = False
        for pattern in skip_patterns:
            if pattern in line:
                skip = True
                break
        
        if not skip:
            cleaned.append(line)
    
    result = "\n".join(cleaned).strip()
    
    return result

def get_template(language: str) -> str:
    """Return a basic template for a language."""
    templates = {
        "Python": '''"""
Auto-generated Python module.
"""

def main():
    """Main entry point."""
    print("Hello from Autogenesis!")

if __name__ == "__main__":
    main()
''',
        "JavaScript": '''/**
 * Auto-generated JavaScript module.
 */

function main() {
    console.log("Hello from Autogenesis!");
}

main();
''',
        "HTML": '''<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Autogenesis Project</title>
    <link rel="stylesheet" href="styles.css">
</head>
<body>
    <h1>Hello from Autogenesis!</h1>
    <script src="main.js"></script>
</body>
</html>
''',
        "CSS": '''/* Modern CSS Reset and Base Styles */
:root {
    --primary: #6366f1;
    --bg: #0f0f0f;
    --surface: #1a1a1a;
    --text: #ffffff;
    --text-muted: #a1a1aa;
    --border: #27272a;
}

* {
    margin: 0;
    padding: 0;
    box-sizing: border-box;
}

body {
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    background: var(--bg);
    color: var(--text);
    line-height: 1.6;
    min-height: 100vh;
}

.container {
    max-width: 1200px;
    margin: 0 auto;
    padding: 2rem;
}

button {
    background: var(--primary);
    color: white;
    border: none;
    padding: 0.75rem 1.5rem;
    border-radius: 0.5rem;
    cursor: pointer;
    font-size: 1rem;
    transition: opacity 0.2s;
}

button:hover {
    opacity: 0.9;
}

.card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 1rem;
    padding: 1.5rem;
}
''',
    }
    return templates.get(language, "# Auto-generated file\n")

def fix_code(
    code: str,
    issues: list,
    idea: str = "",
    filename: str = "main.py",
    preferred_provider: str | None = None,
) -> str:
    """Fix code issues while respecting the file's language."""
    if not issues:
        return code
    
    lang = get_language_info(filename)
    lang_name = lang["name"]
    
    issues_text = "\n".join(f"- {issue}" for issue in issues)
    prompt = f"""You are an expert {lang_name} developer. Fix the following code.

FILE: {filename}
LANGUAGE: {lang_name}

ISSUES TO FIX:
{issues_text}

CURRENT CODE:
{code}

CRITICAL: Return ONLY valid {lang_name} code. No markdown, no explanations."""
    
    result = run_agent(prompt, mode="code", preferred_provider=preferred_provider)
    
    if "code" in result:
        return clean_code(result["code"], lang_name)
    elif "response" in result:
        return clean_code(result["response"], lang_name)
    
    return code
