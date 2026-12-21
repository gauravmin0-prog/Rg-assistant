import unittest

from coding_engine import (
    MAX_REPAIR_ATTEMPTS,
    REQUIRED_CHECKS,
    build_coding_job_plan,
    can_auto_commit,
    repair_attempt_allowed,
    summarize_gate_results,
)


class CodingEnginePolicyTests(unittest.TestCase):
    def passing_checks(self):
        return {name: "passed" for name in REQUIRED_CHECKS}

    def test_plan_contains_backup_before_implementation(self):
        stages = build_coding_job_plan().stages
        self.assertLess(stages.index("backup"), stages.index("implement"))
        self.assertLess(stages.index("create_isolated_branch"), stages.index("implement"))

    def test_auto_commit_requires_backup_and_isolated_branch(self):
        checks = self.passing_checks()
        self.assertFalse(can_auto_commit(checks, backup_created=False, isolated_branch=True))
        self.assertFalse(can_auto_commit(checks, backup_created=True, isolated_branch=False))
        self.assertTrue(can_auto_commit(checks, backup_created=True, isolated_branch=True))

    def test_missing_or_failed_gate_blocks_commit(self):
        checks = self.passing_checks()
        for name in REQUIRED_CHECKS:
            altered = dict(checks)
            altered.pop(name)
            self.assertFalse(can_auto_commit(altered, backup_created=True, isolated_branch=True))
            altered[name] = "failed"
            self.assertFalse(can_auto_commit(altered, backup_created=True, isolated_branch=True))

    def test_skipped_or_pending_gate_blocks_commit(self):
        for status in ("skipped", "pending", "unknown", "not_run"):
            checks = self.passing_checks()
            checks["judge0"] = status
            self.assertFalse(can_auto_commit(checks, backup_created=True, isolated_branch=True))

    def test_repair_budget_is_bounded(self):
        self.assertEqual(MAX_REPAIR_ATTEMPTS, 3)
        self.assertFalse(repair_attempt_allowed(0))
        self.assertTrue(repair_attempt_allowed(1))
        self.assertTrue(repair_attempt_allowed(3))
        self.assertFalse(repair_attempt_allowed(4))
        self.assertFalse(repair_attempt_allowed(True))

    def test_gate_summary_marks_missing_checks(self):
        summary = summarize_gate_results({"ruff": "passed"})
        self.assertEqual(summary["ruff"], "passed")
        self.assertEqual(summary["semgrep"], "not_run")


if __name__ == "__main__":
    unittest.main()
