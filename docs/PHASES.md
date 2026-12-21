# Phases (30 days)

Owners: **A** = documents, **B** = rules and verification, **C** = review, report and platform. See OWNERSHIP.md.
Rule: after every task the system still runs end to end. Freeze features on **day 26**.

## Phase 0: Setup (day 1)
- [ ] All: Git, Python 3.11, Node LTS, Docker Desktop, VS Code, Antigravity installed
- [ ] C: repo created, `docker-compose.yml`, `.env.example`, `.gitignore`, `.agent/rules`
- [ ] B: FastAPI skeleton with `/health` connected to Postgres on 5433
- [ ] A: PaddleOCR installed and one scan read (time-box half a day, else Tesseract)
- [ ] All: `docker compose up` works on all three laptops, first PR reviewed by another member

## Phase 1: Foundation and walking skeleton (days 2-7)
- [ ] B: Alembic migrations for all tables (DATABASE.md)
- [ ] B: Login, roles, seed users. CI for lint and tests
- [ ] A: Synthetic dataset v1 (60 documents, three qualities, CSV of true values)
- [ ] C: React shell, shared UI kit and tokens (DESIGN.md), login page
- [ ] All: **Walking skeleton:** upload -> stub extraction -> one rule -> verdict page
- [ ] Contracts agreed in `docs/contracts/`, sample fixtures committed

## Phase 2: Core pipeline (days 8-14)
- [ ] A: Upload API and storage service, duplicate hash check, document list page
- [ ] A: OCR, classifier (keyword-based first), regex/template extraction, confidence
- [ ] A: Celery jobs with retries and idempotency
- [ ] A: Extracted-fields viewer
- [ ] B: Tenders and bids API and pages, versioned rule sets
- [ ] B: Mock registry service with failure modes
- [ ] C: Review queue UI on fixtures, audit table with insert-only permission
- [ ] **Checkpoint day 14:** A's real extraction feeds B's engine

## Phase 3: Decisions and review (days 15-21)
- [ ] B: Rule engine, about 8-10 rules (PRD), three-state results, verdict logic
- [ ] B: Bid result page with reasons
- [ ] B: Name matching across documents, lookup rules using the mock registry
- [ ] C: Review decisions, verdict recompute, audit entries for every action
- [ ] C: Evidence view and PDF report
- [ ] A: First accuracy run on the dataset
- [ ] **Checkpoint day 21:** B's checks feed C's review queue

## Phase 4: Intelligence, evaluation, finish (days 22-30)
- [ ] C: Thin RAG (BM25 over 2-3 sample tenders), clause beside each result
- [ ] C: Thin LangGraph workflow with a human-review pause
- [ ] A, B: Evaluation script and final tables (EVALUATION.md)
- [ ] All: Failure tests (kill mock registry and a worker mid-run), role-permission tests
- [ ] **Day 26: feature freeze**
- [ ] Days 27-30: bug fixes, README, architecture diagram, demo script, rehearsal

## Cut order if behind
1. RAG -> template explanations. 2. LangGraph -> plain task chain. 3. PDF polish. Never cut: rule engine, review, audit, evaluation.

## Weekly rhythm
Monday plan, Wednesday integration session, Friday demo to each other. Update MEMORY.md status each Friday.
