# RG Coding Engine — Foundation

## Current phase

This is the safety-policy foundation only. It does not yet execute generated code,
connect to Aider/Judge0/Semgrep, mutate project files, or commit changes.

## Required workflow

1. Inspect the repository and task scope.
2. Create a backup from the exact starting commit.
3. Create an isolated task branch.
4. Implement a minimal patch.
5. Run Ruff and Semgrep.
6. Run code/tests in an isolated Judge0 runner.
7. Require GitHub Actions checks.
8. Permit at most three repair attempts.
9. Auto-commit only when the backup and isolated branch exist and every required gate reports exactly `passed`.

Missing, skipped, pending, and failed checks must block commit.

## Security boundary

Do not execute user-generated code inside the FastAPI web process. Do not expose
provider credentials, environment variables, deployment secrets, or private files
to the coding model or execution sandbox. The next phase must add a separate,
resource-limited execution service and a narrowly scoped GitHub integration.
