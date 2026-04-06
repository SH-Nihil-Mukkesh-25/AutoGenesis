"""
Planner Module - Smart project structure planning.
"""
import logging
import os
from .agent import GenerationFailed
from .agent import run_agent
import json

LOGGER = logging.getLogger("autogenesis.planner")

# ── Complexity budget: max files per mode ────────────────────────────
_FILE_BUDGET = {
    "simple": 5,
    "standard": 15,
    "production": 999,  # effectively unlimited
}

# Infra files that should be pruned first when budget is exceeded
_INFRA_PATTERNS = {
    "dockerfile", "docker-compose", ".github", "k8s", "kubernetes",
    "terraform", ".gitlab-ci", "jenkinsfile", "helm",
}


def _is_infra_file(path: str) -> bool:
    """Check if a file path looks like infrastructure."""
    lower = path.lower().replace("\\", "/")
    return any(pat in lower for pat in _INFRA_PATTERNS)


def _is_test_file(path: str) -> bool:
    lower = path.lower().replace("\\", "/")
    return "test" in lower or ".spec." in lower


def enforce_file_budget(plan: dict, generation_mode: str) -> dict:
    """Enforce file-count limits per generation mode. Returns pruned plan."""
    budget = _FILE_BUDGET.get(generation_mode, 15)
    files = plan.get("files", [])
    if len(files) <= budget:
        return plan

    original_count = len(files)

    # Phase 1: remove infra files first
    if len(files) > budget:
        keep = [f for f in files if not _is_infra_file(f.get("path", ""))]
        removed_infra = [f for f in files if _is_infra_file(f.get("path", ""))]
        files = keep
        if removed_infra:
            LOGGER.info("budget pruned %d infra files for mode=%s", len(removed_infra), generation_mode)

    # Phase 2: remove test files if still over budget
    if len(files) > budget:
        keep = [f for f in files if not _is_test_file(f.get("path", ""))]
        removed_tests = [f for f in files if _is_test_file(f.get("path", ""))]
        files = keep
        if removed_tests:
            LOGGER.info("budget pruned %d test files for mode=%s", len(removed_tests), generation_mode)

    # Phase 3: truncate remaining to budget (keep first N, which are usually most important)
    if len(files) > budget:
        LOGGER.info("budget truncating from %d to %d files for mode=%s", len(files), budget, generation_mode)
        files = files[:budget]

    LOGGER.info("file budget enforced: %d -> %d files (mode=%s)", original_count, len(files), generation_mode)
    plan["files"] = files
    return plan

def generate_plan(idea: str, preferred_provider: str | None = None, generation_mode: str = "standard"):
    """
    Generates a smart project plan with appropriate files for the technology.
    """
    # Mode-specific planning instructions
    mode_instructions = ""
    if generation_mode == "simple":
        mode_instructions = """
GENERATION MODE: SIMPLE
- MAXIMUM 5 files total. Do NOT exceed this limit.
- Allowed file types: .html, .css, .js, .json, .md ONLY
- Do NOT create Dockerfiles, CI/CD configs, Kubernetes manifests, test files, or .env files
- Do NOT create package.json or framework configs unless explicitly requested
- Use a single-folder project structure (no deep nesting)
- Focus on working, directly runnable code
- Prefer vanilla HTML/CSS/JS implementations unless a specific framework was explicitly requested
- The output MUST be runnable by simply opening index.html in a browser
"""
    elif generation_mode == "production":
        mode_instructions = """
GENERATION MODE: PRODUCTION
- Include full project structure with proper separation of concerns
- Include configuration files (Dockerfile, CI/CD, etc.)
- Include security configurations where appropriate
- Include environment variable handling
- Use industry-standard project layout
- Plan for 8-15 files with proper architecture
"""
    else:
        mode_instructions = """
GENERATION MODE: STANDARD
- Normal project structure with 5-10 files
- Include appropriate configuration files
- Balance between simplicity and completeness
"""

    prompt = f"""You are a principal software architect. Plan a project for:

IDEA: {idea}

{mode_instructions}

Analyze the idea and determine:
1. What technology/language is best suited
2. What files are needed for a complete, working project
3. What must be configurable/dynamic (no hardcoded business data)

Return ONLY valid JSON:
{{
    "project_name": "project-name",
    "description": "Brief description",
    "tech_stack": ["Python", "Flask"],
    "phases": [
        {{"name": "Phase 1: Setup", "tasks": ["task1", "task2"]}}
    ],
    "files": [
        {{"path": "main.py", "description": "Main entry point", "language": "Python"}},
        {{"path": "templates/index.html", "description": "Homepage", "language": "HTML"}}
    ]
}}

FILE GUIDELINES:
- For web apps: include HTML, CSS, JS files (or modern framework files like JSX/TSX if React/Next was requested)
- For APIs: include routes, models, config files
- For CLI tools: include main.py, utils.py
- Always include appropriate file extensions
- Match file language to extension (.py=Python, .html=HTML, .js=JavaScript)
- For interactive UIs: strictly include files necessary for a premium, highly responsive layout, robust visual styling architecture, and complex client-side state handling.
- Prefer reusable modules/components and clean separated logic.
- Include configuration entry points where needed (.env usage, config files, or constants modules)

QUALITY RULES:
- Output architecture MUST NOT rely on static, hardcoded data when dynamic behavior is expected.
- Maintain rigorous separation of concerns (UI, logic, data access).
- If a UI is requested, the architecture MUST be designed to accommodate a visually stunning, premium frontend with a modern design system, seamless animations, and top-tier responsiveness. Generic MVP design structures are unacceptable.

Keep it focused: 2-5 files for simple ideas, 5-10 for complex, 10-15 for feature-rich premium webs.
Return ONLY the JSON."""
    
    result = run_agent(prompt, mode="plan", preferred_provider=preferred_provider)
    
    # Parse result
    if isinstance(result, dict):
        if "phases" in result and "files" in result:
            return enforce_file_budget(result, generation_mode)
        
        if "response" in result:
            try:
                text = result["response"]
                start = text.find('{')
                end = text.rfind('}') + 1
                if start >= 0 and end > start:
                    parsed = json.loads(text[start:end])
                    if "files" not in parsed:
                        parsed["files"] = detect_files(idea)
                    return enforce_file_budget(parsed, generation_mode)
            except:
                pass
    
    allow_fallback = os.getenv("ALLOW_TEMPLATE_FALLBACK", "false").strip().lower() in {"1", "true", "yes", "on"}
    if allow_fallback:
        fallback = create_smart_fallback(idea)
        return enforce_file_budget(fallback, generation_mode)
    raise GenerationFailed("Planner returned invalid/non-JSON plan and fallback is disabled")

def detect_files(idea: str) -> list:
    """Detect appropriate files based on idea keywords."""
    idea_lower = idea.lower()
    
    if any(w in idea_lower for w in ["web", "website", "html", "frontend"]):
        return [
            {"path": "index.html", "description": "Main HTML page", "language": "HTML"},
            {"path": "styles.css", "description": "Stylesheet", "language": "CSS"},
            {"path": "main.js", "description": "JavaScript logic", "language": "JavaScript"},
        ]
    elif any(w in idea_lower for w in ["api", "rest", "backend", "server"]):
        return [
            {"path": "app.py", "description": "Flask/FastAPI server", "language": "Python"},
            {"path": "routes.py", "description": "API routes", "language": "Python"},
            {"path": "models.py", "description": "Data models", "language": "Python"},
        ]
    elif any(w in idea_lower for w in ["react", "next", "component"]):
        return [
            {"path": "App.tsx", "description": "Main React component", "language": "TypeScript React"},
            {"path": "index.tsx", "description": "Entry point", "language": "TypeScript React"},
            {"path": "styles.css", "description": "Styles", "language": "CSS"},
        ]
    else:
        return [
            {"path": "main.py", "description": "Main entry point", "language": "Python"},
        ]

def create_smart_fallback(idea: str) -> dict:
    """Create a smart fallback plan based on idea analysis."""
    files = detect_files(idea)
    
    return {
        "project_name": "autogenesis-project",
        "description": idea[:100],
        "tech_stack": list(set(f.get("language", "Python") for f in files)),
        "phases": [
            {"name": "Phase 1: Setup", "tasks": ["Initialize project", "Create file structure"]},
            {"name": "Phase 2: Implementation", "tasks": ["Implement core features", "Add styling"]},
            {"name": "Phase 3: Testing", "tasks": ["Test functionality", "Fix bugs"]}
        ],
        "files": files
    }
