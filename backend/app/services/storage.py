import uuid
from pathlib import Path
from typing import Protocol

from app.core.config import get_settings

_ALLOWED_SUFFIXES = frozenset({".pdf", ".png", ".jpg"})


class StorageBackend(Protocol):
    """Abstract interface for private document storage (local folder now, S3 later)."""

    def save(self, data: bytes, suffix: str) -> str:
        """Persist bytes under a random key and return the storage key."""
        ...

    def open(self, key: str) -> bytes:
        """Read and return bytes stored under key."""
        ...

    def delete(self, key: str) -> None:
        """Delete the stored object for key if it exists."""
        ...


class LocalStorageBackend:
    """Filesystem storage backend rooted at a single private directory."""

    def __init__(self, base_dir: str | Path) -> None:
        self.base_dir = Path(base_dir).resolve()

    def _resolve_key(self, key: str) -> Path:
        if not key or "/" in key or "\\" in key or ".." in key:
            raise ValueError("Invalid storage key")
        target = (self.base_dir / key).resolve()
        try:
            target.relative_to(self.base_dir)
        except ValueError as exc:
            raise ValueError("Storage key escapes base directory") from exc
        return target

    def save(self, data: bytes, suffix: str) -> str:
        normalized = suffix.lower()
        if normalized == ".jpeg":
            normalized = ".jpg"
        if normalized not in _ALLOWED_SUFFIXES:
            raise ValueError(f"Unsupported storage suffix: {suffix}")

        self.base_dir.mkdir(parents=True, exist_ok=True)
        key = f"{uuid.uuid4().hex}{normalized}"
        target = self._resolve_key(key)
        target.write_bytes(data)
        return key

    def open(self, key: str) -> bytes:
        target = self._resolve_key(key)
        if not target.is_file():
            raise FileNotFoundError(key)
        return target.read_bytes()

    def delete(self, key: str) -> None:
        target = self._resolve_key(key)
        target.unlink(missing_ok=True)


def get_storage() -> StorageBackend:
    """Return the configured storage backend."""
    settings = get_settings()
    backend = settings.storage_backend.strip().lower()
    if backend == "local":
        return LocalStorageBackend(settings.upload_dir)
    if backend == "s3":
        raise NotImplementedError("S3 storage backend is not implemented yet")
    raise ValueError(f"Unsupported STORAGE_BACKEND: {settings.storage_backend}")
