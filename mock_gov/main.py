"""Mock GST / PAN / Udyam registry FastAPI service (simulation only, port 8001).

Run locally:
    .\\.venv\\Scripts\\python.exe -m uvicorn mock_gov.main:app --reload --port 8001
"""

from __future__ import annotations

import asyncio
from typing import Literal

from fastapi import Depends, FastAPI, Query, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from mock_gov.data import RegistryStore, build_default_store

FailureMode = Literal["timeout", "error", "slow"]

SLOW_DELAY_SECONDS = 2.0
TIMEOUT_DELAY_SECONDS = 10.0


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
    category: str
    simulated: Literal[True] = True


def _not_found() -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND,
        content={
            "error": {
                "code": "not_found",
                "message": "Record not found in simulated registry",
                "details": {},
            },
            "simulated": True,
        },
    )


async def _apply_mode(
    mode: FailureMode | None,
    *,
    slow_seconds: float = SLOW_DELAY_SECONDS,
    timeout_seconds: float = TIMEOUT_DELAY_SECONDS,
) -> JSONResponse | None:
    if mode == "error":
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "error": {
                    "code": "internal_error",
                    "message": "Simulated registry error",
                    "details": {},
                },
                "simulated": True,
            },
        )
    if mode == "slow":
        await asyncio.sleep(slow_seconds)
    elif mode == "timeout":
        await asyncio.sleep(timeout_seconds)
    return None


def create_app(
    store: RegistryStore | None = None,
    *,
    slow_seconds: float = SLOW_DELAY_SECONDS,
    timeout_seconds: float = TIMEOUT_DELAY_SECONDS,
) -> FastAPI:
    """Create the mock government registry FastAPI application."""
    registry = store if store is not None else build_default_store()
    app = FastAPI(
        title="Mock Government Registry (Simulation Only)",
        version="0.1.0",
        description="Synthetic GST, PAN, and Udyam registry for academic prototyping.",
    )

    def get_store() -> RegistryStore:
        return registry

    @app.get("/health")
    async def health() -> dict[str, object]:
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
        mode: FailureMode | None = Query(default=None),  # noqa: B008
        data: RegistryStore = Depends(get_store),  # noqa: B008
    ) -> GstResponse | JSONResponse:
        err = await _apply_mode(mode, slow_seconds=slow_seconds, timeout_seconds=timeout_seconds)
        if err is not None:
            return err
        record = data.gst.get(gstin.strip().upper())
        if record is None:
            return _not_found()
        return GstResponse.model_validate(record)

    @app.get("/pan/{pan}", response_model=PanResponse)
    async def lookup_pan(
        pan: str,
        mode: FailureMode | None = Query(default=None),  # noqa: B008
        data: RegistryStore = Depends(get_store),  # noqa: B008
    ) -> PanResponse | JSONResponse:
        err = await _apply_mode(mode, slow_seconds=slow_seconds, timeout_seconds=timeout_seconds)
        if err is not None:
            return err
        record = data.pan.get(pan.strip().upper())
        if record is None:
            return _not_found()
        return PanResponse.model_validate(record)

    @app.get("/udyam/{udyam_id}", response_model=UdyamResponse)
    async def lookup_udyam(
        udyam_id: str,
        mode: FailureMode | None = Query(default=None),  # noqa: B008
        data: RegistryStore = Depends(get_store),  # noqa: B008
    ) -> UdyamResponse | JSONResponse:
        err = await _apply_mode(mode, slow_seconds=slow_seconds, timeout_seconds=timeout_seconds)
        if err is not None:
            return err
        record = data.udyam.get(udyam_id.strip().upper())
        if record is None:
            return _not_found()
        return UdyamResponse.model_validate(record)

    return app


app = create_app()
