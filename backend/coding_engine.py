"""Safety policy primitives for RG Coding Engine.

This module deliberately does not execute arbitrary code or write to GitHub.
Execution and repository mutation are separate adapters that must be added only
after isolated runners and credentials are configured.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

MAX_REPAIR_ATTEMPTS = 3
REQUIRED_CHECKS = ("ruff", "semgrep", "judge0", "github_actions")
PASS_STATUS = "passed"


@dataclass(frozen=True)
class CodingJobPlan:
    """A deterministic, auditable sequence for a coding task."""

    stages: tuple[str, ...] = (
        "inspect",
        "backup",
        "create_isolated_branch",
        "implement",
        "ruff",
        "semgrep",
        "judge0",
        "github_actions",
        "repair_if_needed",
        "commit_if_all_checks_pass",
    )
    max_repair_attempts: int = MAX_REPAIR_ATTEMPTS
    auto_commit: bool = True


def build_coding_job_plan() -> CodingJobPlan:
    """Return the default safe coding workflow without performing side effects."""
    return CodingJobPlan()


def repair_attempt_allowed(attempt_number: int) -> bool:
    """Whether a 1-based repair attempt is within the configured budget."""
    return isinstance(attempt_number, int) and not isinstance(attempt_number, bool) and 1 <= attempt_number <= MAX_REPAIR_ATTEMPTS


def can_auto_commit(
    checks: Mapping[str, str],
    *,
    backup_created: bool,
    isolated_branch: bool,
    required_checks: tuple[str, ...] = REQUIRED_CHECKS,
) -> bool:
    """Allow a commit only when backup, isolation, and every required check pass.

    Missing, skipped, pending, unknown, or failed checks all fail closed.
    """
    if not backup_created or not isolated_branch or not required_checks:
        return False
    return all(checks.get(name) == PASS_STATUS for name in required_checks)


def summarize_gate_results(checks: Mapping[str, str]) -> dict[str, str]:
    """Return only known gate names and normalized statuses for safe UI reporting."""
    return {
        name: str(checks.get(name, "not_run")).lower()
        for name in REQUIRED_CHECKS
    }
