"""Celery application configuration for background jobs.

Uses Redis (REDIS_URL from core/config.py) as both broker and result backend.
On Windows, start the worker with:
    .\\.venv\\Scripts\\python.exe -m celery -A worker.celery_app worker --loglevel=info --pool=solo
"""

from __future__ import annotations

import sys
from pathlib import Path

from celery import Celery

# Ensure backend/ is importable when Celery starts from the repo root.
_REPO_ROOT = Path(__file__).resolve().parent.parent
_BACKEND_DIR = _REPO_ROOT / "backend"
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from app.core.config import get_settings  # noqa: E402

settings = get_settings()

celery_app = Celery(
    "bidcheck",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["worker.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_track_started=True,
    result_expires=3600,
)
