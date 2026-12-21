# Git Workflow

## Principles
Short-lived branches, small pull requests, always runnable `main`.

## Branches
- `main` is protected: no direct pushes, merges only by pull request with one approval.
- Feature branches: `feat/<owner>-<short-name>` (example: `feat/a-ocr-extraction`).
- Fixes: `fix/<short-name>`. Docs: `docs/<short-name>`. Chores: `chore/<short-name>`.
- Delete branches after merge. Keep branches under three days old.

## Commits (Conventional Commits)
`feat:`, `fix:`, `docs:`, `test:`, `refactor:`, `chore:`
Example: `feat(rules): add PAN-inside-GSTIN cross-field rule`
One logical change per commit. Present tense, under 72 characters.

## Pull requests
1. Rebase on latest `main` before opening.
2. Fill in the PR template (`.github/pull_request_template.md`).
3. All tests pass locally and in CI.
4. Reviewer is the owner of the area the PR touches (see OWNERSHIP.md). Review within one working day.
5. **Squash merge.** Title follows Conventional Commits.
6. Changes to shared files (`docker-compose.yml`, `docs/contracts/*`, migrations, CI) need approval from **all three** members.

## Migrations
Only one person merges a migration at a time. Name them clearly and never edit a merged migration. Rebase and regenerate if two migrations conflict.

## Secrets and data
Never commit `.env`, keys, real documents or the `data/` folder. If a secret is committed, rotate it immediately and tell the team.

## CI (to add in Phase 1)
On every PR: backend lint and tests, frontend lint and build. Block merge on failure.

## Tags
Tag the end of each phase: `phase-1`, `phase-2`, `phase-3`, `phase-4`, `demo`.

## Working with the agent
Each member runs the agent on their own branch. Review every diff before committing. See RULES.md section 7.
