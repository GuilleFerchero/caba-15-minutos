"""Endpoint de isocronas caminables."""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Query

from caba15.api.schemas import IsochroneResponse
from caba15.config import load_config

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/isochrones", tags=["isocronas"])


def _parse_minutes(raw: str) -> list[int]:
    """Convierte '5,10,15' en [5, 10, 15] validando contra la configuración."""
    allowed = set(load_config().isocronas_minutos)
    try:
        values = sorted({int(part) for part in raw.split(",") if part.strip()})
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail="minutes debe ser una lista de enteros separados por coma.",
        ) from exc
    if not values or any(value not in allowed for value in values):
        raise HTTPException(
            status_code=422,
            detail=f"minutes debe usar solo los valores {sorted(allowed)}.",
        )
    return values


@router.get("", response_model=IsochroneResponse)
def get_isochrones(
    lat: float = Query(..., ge=-90, le=90, description="Latitud del origen"),
    lon: float = Query(..., ge=-180, le=180, description="Longitud del origen"),
    minutes: str = Query("5,10,15", description="Minutos separados por coma"),
) -> IsochroneResponse:
    """Calcula isocronas caminables y POIs alcanzables desde un punto.

    Por ahora responde 501 hasta que el motor geoespacial esté implementado y
    exista el cache local de red y POIs.
    """
    parsed = _parse_minutes(minutes)
    logger.info("Solicitud de isocronas en (%s, %s) para %s", lat, lon, parsed)
    raise HTTPException(
        status_code=501,
        detail=(
            "El motor geoespacial todavía no está implementado. "
            "Descargá la red con scripts/download_graph.py y los POIs con "
            "scripts/download_pois.py."
        ),
    )
