# Security and Data Handling

Even with synthetic data, we build as if the data were sensitive.

## Data classification
| Data | Handling |
|---|---|
| Synthetic documents | Allowed in the dataset folder, not committed unless clearly fake and small |
| Real PAN, GST, Udyam or personal documents | **Never** enter the repo, the agent, logs or screenshots |
| Secrets (passwords, keys) | `.env` only, never in Git |

## Rules
1. **Auth:** JWT with short expiry. Passwords hashed (bcrypt or argon2). Roles enforced on the server for every endpoint.
2. **Files:** stored privately, served only through an authenticated endpoint. Validate type and size (PDF, PNG, JPG, max 10 MB). Store under random keys, never the original file name. Sanitise names.
3. **Database:** parameterised queries only (SQLAlchemy). Audit table is insert-only for the app role.
4. **Logs:** no document contents, no full PAN or GSTIN values. Mask to the last four characters.
5. **Secrets:** read from environment variables. Commit `.env.example` only. Rotate if leaked.
6. **Dependencies:** pinned, checked that they exist and are maintained. Run `pip-audit` and `npm audit` before the demo.
7. **CORS:** allow only the frontend origin.
8. **Rate limits:** basic limit on login to slow guessing.
9. **Mock labelling:** every registry response carries `simulated: true` and the UI says so.
10. **Agent hygiene:** do not paste secrets or real documents into the coding agent.

## Out of scope
Penetration testing, compliance certification, real government integrations, production hardening.
Do not claim the system is production-ready or certified.

## Incident steps
Leaked secret: rotate, remove from history if possible, tell the team, note it in MEMORY.md.
