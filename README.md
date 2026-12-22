# Bid Compliance Verification for GeM Procurement

AI-assisted decision-support platform that checks bidder documents (PAN, GST registration,
MSME/Udyam) against tender-specific eligibility rules. Uncertain results go to a human
reviewer, and every result traces back to its document, page, field, tender clause and rule.

> **Academic prototype.** All data is synthetic. Government verification is **simulated by
> mock APIs**. This project has no access to official government databases and is not an
> official GeM or Government of India system.

**Team:** Code Blooded, CVR College of Engineering
**Members:** T Harsh Vardhan Singh, Adluri Amrutha Varshini, Sujith Aalasyam

## How it works (one paragraph)
Upload documents -> classify and OCR -> extract fields with confidence -> validate and
cross-check -> compare with mock registries -> a **deterministic rule engine** returns
`pass`, `fail`, `needs_review` or `skipped` per rule -> reviewers resolve `needs_review`
-> explainable PDF report with an audit trail. AI helps with reading and explaining.
It never makes the compliance decision.

## Quick start
```powershell
Copy-Item .env.example .env
docker compose up -d
docker compose ps
docker compose exec postgres psql -U bidcheck -d bidcheck -c "select 1;"
docker compose exec redis redis-cli ping
```
Postgres runs on **localhost:5433** (not 5432), Redis on **6379**.

### Python environment (Windows PowerShell)
Use **Python 3.12** in `.venv` (do not use system Python 3.15):
```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```
Run Python and pip commands through `.\.venv\Scripts\python.exe`.

## Repo layout
```
backend/     FastAPI app (api, core, models, schemas, services)
worker/      Celery tasks: extraction, rules, reports
mock_gov/    Mock GST / PAN / Udyam registry service (simulation only)
frontend/    React + Vite + TypeScript UI
tests/       unit, integration, failure, evaluation
data/        local uploads and synthetic dataset (git-ignored)
docs/        project documentation (start with MEMORY.md and PRD.md)
.agent/rules Rules for the Antigravity agent
```

## Docs index
| File | Purpose |
|---|---|
| docs/PRD.md | What we build, for whom, and what is out of scope |
| docs/ARCHITECTURE.md | Components, flows, decisions |
| docs/API.md | Endpoint specifications |
| docs/DATABASE.md | Schema and constraints |
| docs/DESIGN.md | UI design system (government-portal style) |
| docs/RULES.md | Engineering rules for humans and agents |
| docs/GIT_WORKFLOW.md | Branches, commits, pull requests |
| docs/PHASES.md | 30-day plan and checklists |
| docs/OWNERSHIP.md | Who builds which feature (vertical ownership) |
| docs/TESTING.md | Test strategy and commands |
| docs/EVALUATION.md | Dataset, metrics, experiments |
| docs/SECURITY.md | Data handling and security rules |
| docs/MEMORY.md | Living project memory: decisions, status, glossary |
| docs/contracts/ | JSON Schemas shared between features |
