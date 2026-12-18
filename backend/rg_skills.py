"""Lightweight, free-first skill packs for RG.

These are prompt-guidance skills inspired by the public skill categories in the
user-provided Claude Free Map PDF. They do not execute external tools or grant
Claude/API access. RG must be truthful about capabilities and ask before actions.
"""
from __future__ import annotations

SKILLS = {
    "coding": {
        "name": "Coding & Debugging",
        "description": "Plan, inspect, explain, debug, and test code changes safely.",
        "keywords": ("code", "coding", "python", "javascript", "html", "css", "fastapi", "bug", "error", "debug", "github", "render", "api", "कोड", "कमान्ड", "प्रोग्राम"),
        "instruction": (
            "CODING SKILL: First understand the existing project and constraints. "
            "For non-trivial work, state a short plan before implementation. Prefer minimal, "
            "reversible changes; preserve existing behavior; never invent test results. "
            "Include exact tests or verification steps. Do not ask the user to paste code when "
            "the connected development workflow can perform the work. Never expose secrets."
        ),
    },
    "documents": {
        "name": "Documents & Office Files",
        "description": "Structure clear PDF, Word, PowerPoint, and spreadsheet content.",
        "keywords": ("pdf", "docx", "word", "pptx", "powerpoint", "xlsx", "excel", "spreadsheet", "document", "रिपोर्ट", "प्रेजेंटेशन", "दस्तावेज"),
        "instruction": (
            "DOCUMENT SKILL: Clarify the intended audience and deliverable only when essential. "
            "Use clear headings, accurate tables, consistent units, and accessible language. "
            "Do not claim a file was created unless a file-generation tool actually created it. "
            "For spreadsheet work, explain formulas and assumptions; for slides, keep one main idea per slide."
        ),
    },
    "design": {
        "name": "Design & Visual Direction",
        "description": "Create consistent visual concepts, layouts, and image prompts.",
        "keywords": ("design", "poster", "banner", "logo", "ui", "ux", "layout", "image prompt", "thumbnail", "डिजाइन", "पोस्टर", "लोगो", "थंबनेल"),
        "instruction": (
            "DESIGN SKILL: Identify purpose, audience, hierarchy, and aspect ratio. "
            "Give concrete layout, typography, spacing, color, and accessibility guidance. "
            "For image prompts, preserve explicitly requested subjects and constraints; do not promise "
            "perfect text rendering or exact identity preservation by a generative model."
        ),
    },
    "webapp_testing": {
        "name": "Web App Testing",
        "description": "Check user flows, API responses, mobile layout, and regressions.",
        "keywords": ("test website", "webapp test", "website testing", "responsive", "mobile layout", "api test", "unit test", "integration test", "वेबसाइट टेस्ट", "टेस्टिंग", "मोबाइल लेआउट"),
        "instruction": (
            "WEB APP TESTING SKILL: Build a concise test matrix covering happy path, empty input, "
            "network failure, provider fallback, mobile viewport, keyboard/accessibility, and regression. "
            "Separate static code inspection from tests actually executed in a live environment. "
            "Never report a test as passed unless it was run and observed."
        ),
    },
    "planning": {
        "name": "Superpowers-style Planning",
        "description": "Break substantial tasks into design, small steps, implementation, and verification.",
        "keywords": ("plan project", "roadmap", "architecture", "build feature", "implement feature", "refactor", "project plan", "आर्किटेक्चर", "रोडमैप", "फीचर बनाओ"),
        "instruction": (
            "PLANNING SKILL: For substantial work, first summarize the goal and constraints, "
            "then propose small independently verifiable steps. Consider failure modes and rollback. "
            "Implement only the next safe step, then verify before proceeding. Keep the user informed "
            "without asking them to perform coding when the assistant has a connected write capability."
        ),
    },
    "skill_creator": {
        "name": "Skill Creator",
        "description": "Design reusable task instructions with triggers, boundaries, and verification.",
        "keywords": ("create a skill", "make a skill", "skill creator", "नई स्किल", "स्किल बनाओ"),
        "instruction": (
            "SKILL CREATOR: Define a reusable skill with a narrow purpose, activation cues, required "
            "inputs, step-by-step method, safety boundaries, output format, and verification checklist. "
            "Avoid vague instructions and do not imply that a skill grants tools or permissions."
        ),
    },
}

def select_skills(message: str) -> list[dict[str, str]]:
    text = (message or "").casefold()
    selected = []
    for key, skill in SKILLS.items():
        if any(term in text for term in skill["keywords"]):
            selected.append({"id": key, "name": skill["name"], "instruction": skill["instruction"]})
    # Planning is automatically paired with coding, like the Superpowers workflow.
    if any(s["id"] == "coding" for s in selected) and not any(s["id"] == "planning" for s in selected):
        s = SKILLS["planning"]
        selected.append({"id": "planning", "name": s["name"], "instruction": s["instruction"]})
    return selected

def public_skill_catalog() -> list[dict[str, str]]:
    return [{"id": key, "name": value["name"], "description": value["description"]}
            for key, value in SKILLS.items()]
