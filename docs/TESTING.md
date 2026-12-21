# Testing

## Layers
| Layer | Tool | What it covers |
|---|---|---|
| Unit | pytest | Evaluators, confidence calculation, format validators, parsers |
| Integration | pytest + test database | API endpoints, migrations, task idempotency |
| Failure | pytest | Registry down, worker crash, duplicate upload, low confidence |
| Evaluation | `tests/evaluation/run_eval.py` | Accuracy and error rates on the labelled dataset |
| Frontend | Vitest + Testing Library | Key components, status chips, forms |
| Manual | Demo script | Two-minute end-to-end run |

## Commands
```powershell
# backend and worker
pytest -q
ruff check . ; ruff format --check .
# frontend
cd frontend ; npm run lint ; npm test ; npm run build
# evaluation
python tests/evaluation/run_eval.py --dataset data/dataset --out docs/results/
```

## Required tests
1. **Every rule evaluator:** pass, fail, missing field, low confidence, and lookup timeout.
2. **Never fail on uncertainty:** property-style test that confidence below threshold never yields `fail`.
3. **Idempotency:** running `verify_bid` twice for the same run creates one row per rule.
4. **Audit append-only:** `UPDATE` and `DELETE` on `audit_log` fail for the app role.
5. **Roles:** officer cannot call reviewer or admin endpoints, reviewer cannot upload.
6. **Duplicate upload:** same file twice returns `409`.
7. **Registry down:** `mode=timeout` and `mode=error` produce `needs_review`.
8. **Rule versioning:** changing rules creates a new version and old runs keep theirs.
9. **Verdict aggregation:** table-driven tests for every combination.

## Fixtures
- `docs/contracts/examples/` holds sample extraction and check files used across features.
- Test database is created and dropped per test session. Tests never touch the dev database.
- Tests never call the internet. Fake the registry client and any LLM.

## Rules
Bug fix = regression test. Flaky tests are fixed or deleted within a day. CI runs on every push to `main`. If the build turns red, fix it before pushing anything else.
