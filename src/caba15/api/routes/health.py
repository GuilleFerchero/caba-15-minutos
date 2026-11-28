"""Endpoint de salud."""

from __future__ import annotations

from fastapi import APIRouter

from caba15.api.schemas import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    """Confirma que la API está viva."""
    return HealthResponse()
