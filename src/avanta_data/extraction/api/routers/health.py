"""Operational endpoints."""

from __future__ import annotations

from fastapi import APIRouter

from avanta_data.extraction.api.schemas import HealthResponse

router = APIRouter(tags=["operations"])


@router.get("/health", summary="Liveness check")
async def health() -> HealthResponse:
    """Report that the process is alive. It does not contact any provider; use
    ``GET /v1/sources/availability`` to probe the sources."""
    return HealthResponse(status="ok")
