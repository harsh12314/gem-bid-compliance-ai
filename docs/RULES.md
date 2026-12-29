# Engineering Rules

These apply to humans and to the coding agent. If a rule is wrong, change it in a PR, do not ignore it.

## 1. Core principles
1. **Deterministic decisions.** Compliance outcomes come from the rule engine. AI never decides pass or fail.
2. **Uncertainty is not failure.** Low confidence, missing input or lookup errors produce `needs_review`.
3. **Everything is traceable.** Each result stores rule id, rule version, inputs, reason and evidence.
4. **Mock is labelled.** Simulated registry results are always marked simulated in code, API and UI.
5. **Synthetic data only.** No real PAN, GST, Udyam or personal data anywhere.

## 2. Python (backend, worker, mock_gov)
- Python 3.12 in `.venv` (`.\.venv\Scripts\python.exe` on Windows PowerShell; do not use system Python 3.15). Type hints on public functions, `ruff` for lint and format.
- Pydantic models for every request and response. No raw dicts across layers.
- Routers are thin. Logic lives in `services/` and `rules/`.
- Config only through `core/config.py` reading environment variables.
- Database access only through SQLAlchemy sessions, schema changes only through Alembic.
- Celery tasks must be idempotent. Re-running a task must not duplicate rows.
- External calls (registry, OCR, LLM) have timeouts and retries with backoff.
- No `print`. Use the logger. Never log document contents or personal data.
- Pin versions in `requirements.txt` and verify a package exists, is maintained, and supports Python 3.12 on Windows before adding it.

## 3. Rule engine
- One evaluator function per rule type, registered in `rules/registry.py`.
- Evaluators are pure functions of `(rule, context)`. Lookups go through an injected client so tests can fake them.
- Every evaluator has tests for: pass, fail, missing field, low confidence, and (for lookups) timeout.
- Never return `fail` when any input is below the confidence threshold.

## 4. Frontend
- React 18, TypeScript strict mode, Vite, ESLint and Prettier.
- Use tokens from `tokens.css` only. No hard-coded colours.
- Server calls through one API client module with typed responses.
- Every screen handles loading, empty, error and success states.
- Follow DESIGN.md. Shared components live in `components/ui/`.

## 5. API
- Follow API.md exactly. Change the spec first, in the same PR as the code.
- Use the standard error shape. Validate all input. Return `202` for long work.

## 6. Testing
- New code ships with tests. Bug fixes ship with a regression test.
- Tests must be deterministic and not call the internet.
- See TESTING.md for commands and required failure tests.

## 7. Working with the coding agent (Antigravity)
- Before planning or building any feature, the agent must check GitHub first (`git fetch origin`, `git log HEAD..origin/main --oneline`, and `docs/OWNERSHIP.md`) to confirm it is not already claimed or built. If new commits exist, tell the user before pulling and installing updated dependencies.
- Give the agent a written brief (screens, endpoints, tables, tests, done criteria) and ask for a **plan first**.
- Keep tasks small: one endpoint, one migration, one screen.
- The agent may edit only the files of the feature it was asked to change. Shared files need team approval.
- Review every diff. Run the tests yourself. You must be able to explain every line.
- Never paste secrets, real documents or credentials into the agent.
- Do not trust package names, versions or commands the agent suggests until you have checked they exist.
- Do not let the agent resolve merge conflicts unsupervised, force-push, or rewrite Git history. Read the merged result.
- Record non-obvious design choices in `docs/MEMORY.md`.
- Check the college's policy on AI-assisted code and disclose use where required.

## 8. Definition of done
A task is done when: the code is pushed to `main` after a pull and merge (or merged by PR if you used one), tests pass, docs updated (API.md, DATABASE.md or DESIGN.md if affected), the feature can be demoed in two minutes, and an evaluation number exists where the feature has one.

## 9. Forbidden
- Real government data or credentials. Claiming mock results are official verification.
- Committing secrets or `data/`.
- Editing merged migrations.
- Silent changes to docs/contracts.
- LLM-made compliance decisions.
