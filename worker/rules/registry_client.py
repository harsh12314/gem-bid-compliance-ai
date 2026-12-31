"""HTTP client for the simulated mock_gov registry service (with timeout and retries).

All responses carry `simulated=True`. Personal identifiers are never logged in full.
"""

from __future__ import annotations

import time
from typing import Literal

import httpx

from app.core.logging import get_logger
from worker.rules.types import RegistryLookupResult

logger = get_logger(__name__)

RegistryKind = Literal["gst", "pan", "udyam"]


def _mask_id(value: str) -> str:
    cleaned = value.strip()
    if len(cleaned) <= 4:
        return "****"
    return f"{'*' * (len(cleaned) - 4)}{cleaned[-4:]}"


class HttpRegistryClient:
    """Client calling the local mock_gov service over HTTP with bounded retries."""

    def __init__(
        self,
        base_url: str = "http://localhost:8001",
        *,
        timeout_seconds: float = 3.0,
        max_retries: int = 1,
        backoff_seconds: float = 0.2,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.backoff_seconds = backoff_seconds

    def _lookup(self, registry: RegistryKind, identifier: str) -> RegistryLookupResult:
        key = identifier.strip().upper()
        url = f"{self.base_url}/{registry}/{key}"

        last_status: Literal["error", "timeout"] = "error"
        last_message = "lookup unavailable"

        for attempt in range(self.max_retries + 1):
            try:
                with httpx.Client(timeout=self.timeout_seconds) as client:
                    resp = client.get(url)
                if resp.status_code == 200:
                    payload = resp.json()
                    return RegistryLookupResult(
                        status="found",
                        registry=registry,
                        identifier=key,
                        data=payload if isinstance(payload, dict) else {},
                        simulated=True,
                    )
                if resp.status_code == 404:
                    return RegistryLookupResult(
                        status="not_found",
                        registry=registry,
                        identifier=key,
                        data={},
                        simulated=True,
                    )
                last_status = "error"
                last_message = f"simulated registry returned HTTP {resp.status_code}"
                logger.warning(
                    "Mock registry error registry=%s id=%s status=%s",
                    registry,
                    _mask_id(key),
                    resp.status_code,
                )
            except httpx.TimeoutException:
                last_status = "timeout"
                last_message = "simulated registry lookup timed out"
                logger.warning(
                    "Mock registry timeout registry=%s id=%s attempt=%s",
                    registry,
                    _mask_id(key),
                    attempt + 1,
                )
            except Exception as exc:
                last_status = "error"
                last_message = "simulated registry lookup unavailable"
                logger.warning(
                    "Mock registry failure registry=%s id=%s error=%s",
                    registry,
                    _mask_id(key),
                    type(exc).__name__,
                )

            if attempt < self.max_retries:
                time.sleep(self.backoff_seconds * (2**attempt))

        return RegistryLookupResult(
            status=last_status,
            registry=registry,
            identifier=key,
            data={},
            simulated=True,
            error_message=last_message,
        )

    def lookup_gst(self, gstin: str) -> RegistryLookupResult:
        return self._lookup("gst", gstin)

    def lookup_pan(self, pan: str) -> RegistryLookupResult:
        return self._lookup("pan", pan)

    def lookup_udyam(self, udyam_id: str) -> RegistryLookupResult:
        return self._lookup("udyam", udyam_id)
