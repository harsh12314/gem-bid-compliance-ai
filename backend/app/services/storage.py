"""Storage interface for uploaded documents and generated reports.

Supports local filesystem storage (STORAGE_BACKEND=local) now and leaves room for
an S3 backend (boto3) later. MinIO is intentionally not used.
"""

from __future__ import annotations

import re
import uuid
from pathlib import Path
from typing import BinaryIO, Protocol

from app.core.config import get_settings

_SAFE_KEY_RE = re.compile(r"^[0-9a-f]{32}\.(pdf|png|jpg)$")


class StorageBackend(Protocol):
    """Abstract interface for private document storage."""

    def save(self, data: bytes, ext: str) -> str:
        """Persist bytes under a random storage key and return that key."""
        ...

    def open(self, key: str) -> BinaryIO:
        """Open a stored file for binary reading."""
        ...

    def delete(self, key: str) -> None:
        """Delete a stored file if it exists."""
        ...


class LocalStorageBackend:
    """Stores files privately inside UPLOAD_DIR using random UUID filenames."""

    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir.resolve()

    def _resolve_key(self, key: str) -> Path:
        if not _SAFE_KEY_RE.match(key):
            raise ValueError("Invalid storage key")
        target = (self.base_dir / key).resolve()
        if target.parent != self.base_dir:
            raise ValueError("Storage key escapes upload directory")
        return target

    def save(self, data: bytes, ext: str) -> str:
        normalized_ext = ext.lower()
        if normalized_ext == ".jpeg":
            normalized_ext = ".jpg"
        if normalized_ext not in {".pdf", ".png", ".jpg"}:
            raise ValueError(f"Unsupported file extension: {ext}")

        self.base_dir.mkdir(parents=True, exist_ok=True)
        key = f"{uuid.uuid4().hex}{normalized_ext}"
        target = self._resolve_key(key)
        target.write_bytes(data)
        return key

    def open(self, key: str) -> BinaryIO:
        target = self._resolve_key(key)
        if not target.is_file():
            raise FileNotFoundError(key)
        return target.open("rb")

    def delete(self, key: str) -> None:
        target = self._resolve_key(key)
        target.unlink(missing_ok=True)


def get_storage() -> StorageBackend:
    """Return the configured storage backend from application settings."""
    settings = get_settings()
    backend = settings.storage_backend.lower()
    if backend == "local":
        return LocalStorageBackend(Path(settings.upload_dir))
    raise NotImplementedError(f"Unsupported storage backend: {settings.storage_backend}")
