import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import ProgrammingError

from app.core.db import get_engine, get_session_factory
from app.models.entities import AuditLog, Tender, User

EXPECTED_TABLES = {
    "users",
    "tenders",
    "tender_rule_versions",
    "tender_clauses",
    "bids",
    "documents",
    "extractions",
    "verification_runs",
    "checks",
    "reviews",
    "audit_log",
}


def test_schema_tables_exist() -> None:
    inspector = inspect(get_engine())
    tables = set(inspector.get_table_names())
    assert EXPECTED_TABLES.issubset(tables)


def test_seed_users_and_sample_tender_exist() -> None:
    with get_session_factory()() as db:
        roles = {u.role for u in db.query(User).all()}
        assert {"admin", "officer", "reviewer"}.issubset(roles)
        assert db.query(Tender).count() >= 1


def test_audit_log_is_append_only_for_app_role() -> None:
    engine = get_engine()
    with engine.begin() as conn:
        # Switch to restricted role inside transaction (automatically reverted on exit).
        conn.execute(text("SET LOCAL ROLE bidcheck_app"))
        inserted_id = conn.execute(
            text(
                "INSERT INTO audit_log (action, entity_type, details) "
                "VALUES ('test.event', 'system', '{\"ok\": true}'::jsonb) "
                "RETURNING id"
            )
        ).scalar_one()
        assert inserted_id is not None

        with pytest.raises(ProgrammingError):
            with conn.begin_nested():
                conn.execute(
                    text("UPDATE audit_log SET action = 'tampered' WHERE id = :id"),
                    {"id": inserted_id},
                )

        with pytest.raises(ProgrammingError):
            with conn.begin_nested():
                conn.execute(
                    text("DELETE FROM audit_log WHERE id = :id"),
                    {"id": inserted_id},
                )

    # Clean up the synthetic test row as the owner role so dev DB stays tidy.
    with get_session_factory()() as db:
        db.query(AuditLog).filter(AuditLog.action == "test.event").delete()
        db.commit()
