# Phases (30 days)

Features are claimed in `docs/OWNERSHIP.md`. The numbers in brackets are the feature numbers in that table.
Rule: after every task the system still runs end to end. Freeze features on **day 26**.

## Phase 0: Setup (day 1)
- [ ] Everyone: Git, Python 3.12 (`.venv`), Node LTS, Docker Desktop, VS Code and Antigravity installed, repo cloned, `docker compose up` works
- [x] Foundation [#1]: compose stack, FastAPI skeleton, `/health` connected to Postgres on port 5433
- [ ] OCR smoke test: PaddleOCR installed and one scan read (time-box half a day, else Tesseract)
- [ ] Everyone: Git configured, first pull and push tested (see GIT_WORKFLOW.md)

## Phase 1: Foundation and walking skeleton (days 2-7)
- [ ] Schema and login [#2]
- [ ] Synthetic dataset v1 [#3]: 60 documents, three qualities, CSV of true values
- [ ] App shell and UI kit [#4], following DESIGN.md
- [ ] CI that runs lint and tests on every push to `main`
- [ ] **Walking skeleton:** upload -> stub extraction -> one rule -> verdict page
- [ ] Contracts in `docs/contracts/` checked against the sample files

## Phase 2: Core pipeline (days 8-14)
- [ ] Tenders and bids [#5]
- [ ] Document upload [#6]
- [ ] OCR and extraction [#7]
- [ ] Background jobs [#8]
- [ ] Mock registry [#9]
- [ ] **Checkpoint day 14:** real extraction output feeds the rule engine

## Phase 3: Decisions and review (days 15-21)
- [ ] Rule engine and results [#10]
- [ ] Review queue [#11]
- [ ] Audit log and evidence view [#12]
- [ ] PDF report [#13]
- [ ] First accuracy run on the dataset
- [ ] **Checkpoint day 21:** rule results flow into the review queue

## Phase 4: Intelligence, evaluation, finish (days 22-30)
- [ ] Evaluation [#14]
- [ ] Failure and security tests [#15]
- [ ] Thin RAG [#16] and thin LangGraph [#17] if on schedule
- [ ] Docs and demo [#18]
- [ ] **Day 26: feature freeze**
- [ ] Days 27-30: bug fixes, final tables, rehearsal of the two-minute demo

## Cut order if behind
1. RAG: use template explanations. 2. LangGraph: use a plain task chain. 3. PDF polish.
Never cut: rule engine, review, audit log, evaluation.

## Weekly rhythm
- **Monday:** agree which features each person claims this week.
- **Wednesday:** everyone pulls, runs the full flow together, and fixes integration problems.
- **Friday:** demo to each other, update `MEMORY.md` status, tag the phase if it ended.
