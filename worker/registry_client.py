"""Injectable HTTP client for the simulated GST / PAN / Udyam registry.

All lookup failures, timeouts, and 5xx errors return ``status="unavailable"`` so the
deterministic rule engine (Feature #10) always routes them to ``needs_review``, never ``fail``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal, Protocol

import httpx

LookupStatus = Literal["ok", "not_found", "unavailable"]


@dataclass(frozen=True)
class RegistryLookupResult:
    """Normalized outcome of a simulated registry lookup."""

    status: LookupStatus
    data: dict[str, Any] | None = None
    reason: str | None = None
    simulated: bool = True


class RegistryClient(Protocol):
    """Protocol implemented by real HTTP and fake test registry clients."""

    def lookup_gst(self, gstin: str) -> RegistryLookupResult: ...

    def lookup_pan(self, pan: str) -> RegistryLookupResult: ...

    def lookup_udyam(self, udyam_id: str) -> RegistryLookupResult: ...


class HttpRegistryClient:
    """Timeout-bounded httpx client talking to the local mock_gov service."""

    def __init__(
        self,
        base_url: str = "http://localhost:8001",
        timeout_seconds: float = 3.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self._transport = transport

    def _get(self, path: str, mode: str | None = None) -> RegistryLookupResult:
        params = {"mode": mode} if mode else None
        try:
            with httpx.Client(
                base_url=self.base_url,
                timeout=self.timeout_seconds,
                transport=self._transport,
            ) as client:
                resp = client.get(path, params=params)
        except httpx.TimeoutException:
            return RegistryLookupResult(
                status="unavailable",
                reason="Simulated registry lookup timed out.",
                simulated=True,
            )
        except httpx.HTTPError:
            return RegistryLookupResult(
                status="unavailable",
                reason="Simulated registry lookup is unavailable.",
                simulated=True,
            )

        if resp.status_code == 404:
            return RegistryLookupResult(
                status="not_found",
                reason="Identifier was not found in the simulated registry.",
                simulated=True,
            )
        if resp.status_code >= 400:
            return RegistryLookupResult(
                status="unavailable",
                reason="Simulated registry returned an error.",
                simulated=True,
            )

        payload = resp.json()
        return RegistryLookupResult(
            status="ok",
            data=payload,
            simulated=bool(payload.get("simulated", True)),
        )

    def lookup_gst(self, gstin: str, mode: str | None = None) -> RegistryLookupResult:
        return self._get(f"/gst/{gstin.strip().upper()}", mode=mode)

    def lookup_pan(self, pan: str, mode: str | None = None) -> RegistryLookupResult:
        return self._get(f"/pan/{pan.strip().upper()}", mode=mode)

    def lookup_udyam(self, udyam_id: str, mode: str | None = None) -> RegistryLookupResult:
        return self._get(f"/udyam/{udyam_id.strip().upper()}", mode=mode)
