"""Standalone simulated government registry API (runs on port 8001).

Every response explicitly includes `"simulated": true`.
Failure modes supported via `?mode=`:
- `slow`: sleeps `SLOW_DELAY_SECONDS` (default 2.0 s) before responding.
- `timeout`: sleeps `TIMEOUT_DELAY_SECONDS` (default 5.0 s, past the 3 s client timeout).
- `error`: returns HTTP 500 with `"simulated": true`.
"""

from __future__ import annotations

import asyncio
import logging
import os
from typing import Literal

from fastapi import FastAPI, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from mock_gov.data import RegistryStore, create_registry_store, mask_id

logger = logging.getLogger(__name__)

SLOW_DELAY_SECONDS = float(os.getenv("MOCK_GOV_SLOW_SLEEP_SECONDS", "2.0"))
TIMEOUT_DELAY_SECONDS = float(os.getenv("MOCK_GOV_TIMEOUT_SLEEP_SECONDS", "5.0"))


class GstResponse(BaseModel):
    gstin: str
    legal_name: str
    status: Literal["active", "cancelled"]
    simulated: Literal[True] = True


class PanResponse(BaseModel):
    pan: str
    name: str
    valid: bool
    simulated: Literal[True] = True


class UdyamResponse(BaseModel):
    udyam: str
    enterprise_name: str
    category: Literal["Micro", "Small", "Medium"]
    simulated: Literal[True] = True


def _simulated_error(status_code: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "error": {"code": code, "message": message, "details": {}},
            "simulated": True,
        },
    )


async def _apply_mode(mode: str | None) -> JSONResponse | None:
    if mode is None:
        return None
    normalized = mode.strip().lower()
    if normalized == "slow":
        await asyncio.sleep(SLOW_DELAY_SECONDS)
        return None
    if normalized == "timeout":
        await asyncio.sleep(TIMEOUT_DELAY_SECONDS)
        return None
    if normalized == "error":
        return _simulated_error(500, "simulated_error", "Simulated registry internal error")
    return _simulated_error(
        400,
        "validation_error",
        "Unsupported mode. Use one of: slow, timeout, error.",
    )


def create_app(store: RegistryStore | None = None) -> FastAPI:
    """Create and configure the simulated mock registry FastAPI app."""
    registry = store if store is not None else create_registry_store()

    app = FastAPI(
        title="Mock Government Registry (Simulation Only)",
        version="0.1.0",
        description=(
            "Academic simulation of GST, PAN, and Udyam lookup endpoints. "
            "Never connected to official government databases."
        ),
    )

    @app.get("/health")
    def health() -> dict[str, object]:
        return {
            "status": "ok",
            "simulated": True,
            "counts": {
                "gst": len(registry.gst),
                "pan": len(registry.pan),
                "udyam": len(registry.udyam),
            },
        }

    @app.get("/gst/{gstin}", response_model=GstResponse)
    async def lookup_gst(
        gstin: str,
        mode: str | None = Query(default=None),
    ) -> GstResponse | JSONResponse:
        mode_resp = await _apply_mode(mode)
        if mode_resp is not None:
            return mode_resp

        key = gstin.strip().upper()
        logger.info("Simulated GST lookup id=%s", mask_id(key))
        record = registry.gst.get(key)
        if record is None:
            return _simulated_error(404, "not_found", "GSTIN not found in simulated registry")
        return GstResponse(
            gstin=record.gstin,
            legal_name=record.legal_name,
            status=record.status,
            simulated=True,
        )

    @app.get("/pan/{pan}", response_model=PanResponse)
    async def lookup_pan(
        pan: str,
        mode: str | None = Query(default=None),
    ) -> PanResponse | JSONResponse:
        mode_resp = await _apply_mode(mode)
        if mode_resp is not None:
            return mode_resp

        key = pan.strip().upper()
        logger.info("Simulated PAN lookup id=%s", mask_id(key))
        record = registry.pan.get(key)
        if record is None:
            return _simulated_error(404, "not_found", "PAN not found in simulated registry")
        return PanResponse(
            pan=record.pan,
            name=record.name,
            valid=record.valid,
            simulated=True,
        )

    @app.get("/udyam/{udyam_id}", response_model=UdyamResponse)
    async def lookup_udyam(
        udyam_id: str,
        mode: str | None = Query(default=None),
    ) -> UdyamResponse | JSONResponse:
        mode_resp = await _apply_mode(mode)
        if mode_resp is not None:
            return mode_resp

        key = udyam_id.strip().upper()
        logger.info("Simulated Udyam lookup id=%s", mask_id(key))
        record = registry.udyam.get(key)
        if record is None:
            return _simulated_error(404, "not_found", "Udyam ID not found in simulated registry")
        return UdyamResponse(
            udyam=record.udyam,
            enterprise_name=record.enterprise_name,
            category=record.category,
            simulated=True,
        )

    return app


app = create_app()
