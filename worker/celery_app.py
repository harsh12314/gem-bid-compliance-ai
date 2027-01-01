r"""Celery application configuration backed by Redis.

On Windows, run the worker with ``--pool=solo``:
    .\.venv\Scripts\python.exe -m celery -A worker.celery_app worker --pool=solo --loglevel=info
"""

from __future__ import annotations

import sys
from pathlib import Path

from celery import Celery

# Ensure backend/ is importable when the worker starts from the repository root.
_BACKEND_DIR = str(Path(__file__).resolve().parent.parent / "backend")
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

from app.core.config import get_settings  # noqa: E402


def create_celery_app() -> Celery:
    """Create and configure the shared Celery instance."""
    settings = get_settings()
    app = Celery(
        "bidcheck",
        broker=settings.redis_url,
        backend=settings.redis_url,
        include=["worker.tasks"],
    )
    app.conf.update(
        task_serializer="json",
        accept_content=["json"],
        result_serializer="json",
        timezone="UTC",
        enable_utc=True,
        task_track_started=True,
        # Crash safety: acknowledge only after task finishes and fetch one job at a time.
        task_acks_late=True,
        task_reject_on_worker_lost=True,
        worker_prefetch_multiplier=1,
        broker_connection_retry_on_startup=True,
    )
    return app


celery_app = create_celery_app()
