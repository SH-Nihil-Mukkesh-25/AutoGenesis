"""
Skill Tree System for Autogenesis AI.
Tracks skills learned at each level.
"""
import json
from pathlib import Path

SKILLS_FILE = Path("storage/skills.json")

# Skill tree definition
SKILL_TREE = {
    "Baby": {
        "level_min": 0,
        "skills": [
            {"id": "html", "name": "HTML Basics"},
            {"id": "css", "name": "CSS Styling"},
        ]
    },
    "Child": {
        "level_min": 10,
        "skills": [
            {"id": "js", "name": "JavaScript"},
            {"id": "python", "name": "Python Basics"},
            {"id": "json", "name": "JSON/APIs"},
        ]
    },
    "Teen": {
        "level_min": 25,
        "skills": [
            {"id": "api", "name": "REST APIs"},
            {"id": "docker", "name": "Docker"},
            {"id": "testing", "name": "Unit Testing"},
        ]
    },
    "Adult": {
        "level_min": 50,
        "skills": [
            {"id": "react", "name": "React/Next.js"},
            {"id": "flask", "name": "Flask/FastAPI"},
            {"id": "cicd", "name": "CI/CD"},
            {"id": "sql", "name": "Databases"},
        ]
    },
    "Expert": {
        "level_min": 75,
        "skills": [
            {"id": "auth", "name": "Authentication"},
            {"id": "deploy", "name": "Cloud Deploy"},
            {"id": "perf", "name": "Performance"},
            {"id": "security", "name": "Security"},
        ]
    },
    "Sage": {
        "level_min": 95,
        "skills": [
            {"id": "arch", "name": "System Design"},
            {"id": "ml", "name": "ML Integration"},
            {"id": "scale", "name": "Scalability"},
            {"id": "mentor", "name": "Code Review"},
        ]
    }
}

def get_unlocked_skills(level: int) -> dict:
    """Get all skills unlocked at current level."""
    from .intelligence import get_stats
    stats = get_stats()
    langs = [l.lower() for l in stats.get("languages_used", [])]
    
    # Auto-award basic language badges if found in intelligence
    if "html" in langs: award_skill_badge("html")
    if "css" in langs: award_skill_badge("css")
    if "javascript" in langs or "js" in langs: award_skill_badge("js")
    if "typescript" in langs or "ts" in langs: award_skill_badge("js")
    if "python" in langs: award_skill_badge("python")
    if "json" in langs: award_skill_badge("json")
    if "react" in langs or "next" in langs or "nextjs" in langs or "tsx" in langs or "jsx" in langs: award_skill_badge("react")
    if "flask" in langs or "fastapi" in langs: award_skill_badge("flask")
    if "sql" in langs: award_skill_badge("sql")

    earned_badges = get_badges()
    
    unlocked = []
    locked = []
    current_stage = "Baby"
    
    for stage_name, stage_data in SKILL_TREE.items():
        stage_unlocked = level >= stage_data["level_min"]
        if stage_unlocked:
            current_stage = stage_name
        
        for skill in stage_data["skills"]:
            # Skill is unlocked if the stage is unlocked AND the badge was explicitly earned
            is_skill_unlocked = stage_unlocked and (skill["id"] in earned_badges)
            skill_dict = {**skill, "stage": stage_name, "unlocked": is_skill_unlocked}
            if is_skill_unlocked:
                unlocked.append(skill_dict)
            else:
                locked.append(skill_dict)
    
    return {
        "current_stage": current_stage,
        "unlocked": unlocked,
        "locked": locked,
        "total_unlocked": len(unlocked),
        "total_skills": sum(len(stage["skills"]) for stage in SKILL_TREE.values())
    }

def get_skill_tree_data(level: int) -> dict:
    """Get complete skill tree data for UI."""
    skills_data = get_unlocked_skills(level)
    earned_badges = get_badges()
    
    stages = []
    for stage_name, stage_data in SKILL_TREE.items():
        is_stage_unlocked = level >= stage_data["level_min"]
        is_current = skills_data["current_stage"] == stage_name
        
        stages.append({
            "name": stage_name,
            "level_min": stage_data["level_min"],
            "unlocked": is_stage_unlocked,
            "current": is_current,
            "skills": [
                {**s, "unlocked": is_stage_unlocked and (s["id"] in earned_badges)} 
                for s in stage_data["skills"]
            ]
        })
    
    return {
        "stages": stages,
        "current_stage": skills_data["current_stage"],
        "unlocked_count": skills_data["total_unlocked"],
        "total_count": skills_data["total_skills"],
        "progress_percent": round(skills_data["total_unlocked"] / max(1, skills_data["total_skills"]) * 100)
    }

def award_skill_badge(skill_id: str) -> bool:
    """Award a specific skill badge (for manual unlocks)."""
    SKILLS_FILE.parent.mkdir(exist_ok=True)
    
    badges = []
    if SKILLS_FILE.exists():
        badges = json.loads(SKILLS_FILE.read_text())
    
    if skill_id not in badges:
        badges.append(skill_id)
        SKILLS_FILE.write_text(json.dumps(badges))
        return True
    return False

def get_badges() -> list:
    """Get all earned badges."""
    if SKILLS_FILE.exists():
        return json.loads(SKILLS_FILE.read_text())
    return []
