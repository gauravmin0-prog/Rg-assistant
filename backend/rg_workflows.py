"""Deterministic workflow plans used by RG's skill-guided chat."""
from __future__ import annotations

def build_workflow(skill_ids: list[str]) -> dict:
    ids = set(skill_ids)
    if "coding" in ids or "planning" in ids or "webapp_testing" in ids:
        stages = [
            {"id": "inspect", "label": "Inspect current files and constraints"},
            {"id": "plan", "label": "Make a minimal, reversible implementation plan"},
            {"id": "implement", "label": "Apply the smallest safe code change"},
            {"id": "test", "label": "Run focused tests and relevant regression checks"},
            {"id": "report", "label": "Report exact changes, test evidence, and unverified items"},
        ]
        boundaries = [
            "Do not invent repository access, test execution, or deployment success.",
            "Never expose secrets; do not run destructive commands without explicit approval.",
            "If a required tool or credential is unavailable, explain the blocker and provide a safe handoff.",
        ]
        return {"id": "software_change", "title": "Inspect → Plan → Implement → Test → Report",
                "stages": stages, "boundaries": boundaries}
    if "documents" in ids:
        return {"id": "document", "title": "Requirements → Draft → Validate → Deliver",
                "stages": [
                    {"id": "requirements", "label": "Confirm audience and deliverable"},
                    {"id": "draft", "label": "Prepare structured content"},
                    {"id": "validate", "label": "Check facts, units, formatting, and completeness"},
                    {"id": "deliver", "label": "Deliver the artifact or clearly state what remains"},
                ],
                "boundaries": ["Do not claim a file exists unless a file tool created it."]}
    if "design" in ids:
        return {"id": "design", "title": "Purpose → Layout → Review",
                "stages": [
                    {"id": "purpose", "label": "Identify audience and goal"},
                    {"id": "layout", "label": "Define hierarchy, spacing, typography, and colors"},
                    {"id": "review", "label": "Check constraints and accessibility"},
                ], "boundaries": ["Do not promise generative image output will perfectly preserve text or identity."]}
    return {"id": "general", "title": "Understand → Answer → Verify",
            "stages": [
                {"id": "understand", "label": "Understand the request"},
                {"id": "answer", "label": "Provide the most useful response"},
                {"id": "verify", "label": "State uncertainty and next check if needed"},
            ], "boundaries": ["Do not claim actions or tests that were not performed."]}
