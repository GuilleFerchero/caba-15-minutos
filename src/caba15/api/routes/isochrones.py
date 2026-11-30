"""Endpoint de isocronas caminables."""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Query

from caba15.api.schemas import IsochronePolygon, IsochroneResponse
from caba15.config import load_config
from caba15.geo.graph import GraphNotFoundError
from caba15.geo.isochrones import compute_isochrones
from caba15.geo.pois import PoisNotFoundError, collect_pois_by_isochrone, load_pois
from caba15.geo.projection import to_wgs84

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


def _parse_categories(raw: str | None) -> list[str] | None:
    """Convierte 'salud,transporte' en una lista validada contra la configuración.

    Devuelve ``None`` cuando no se pide filtro (todas las categorías).
    """
    if raw is None or not raw.strip():
        return None
    allowed = list(load_config().categorias_poi)
    values = [part.strip() for part in raw.split(",") if part.strip()]
    if not values:
        return None
    invalid = [value for value in values if value not in allowed]
    if invalid:
        raise HTTPException(
            status_code=422,
            detail=f"Categorías inválidas: {invalid}. Válidas: {allowed}.",
        )
    return sorted(set(values))


@router.get("", response_model=IsochroneResponse)
def get_isochrones(
    lat: float = Query(..., ge=-90, le=90, description="Latitud del origen"),
    lon: float = Query(..., ge=-180, le=180, description="Longitud del origen"),
    minutes: str = Query("5,10,15", description="Minutos separados por coma"),
    categorias: str | None = Query(
        None,
        description="Categorías separadas por coma; vacío o ausente devuelve todas.",
    ),
) -> IsochroneResponse:
    """Calcula isocronas caminables y POIs alcanzables desde un punto."""
    parsed = _parse_minutes(minutes)
    parsed_categories = _parse_categories(categorias)
    logger.info(
        "Solicitud de isocronas en (%s, %s) para %s y categorías %s",
        lat,
        lon,
        parsed,
        parsed_categories or "todas",
    )

    try:
        isochrones_metric = compute_isochrones(lat, lon, parsed)
        pois = load_pois()
    except (GraphNotFoundError, PoisNotFoundError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    isochrones_wgs = to_wgs84(isochrones_metric)
    return IsochroneResponse(
        origin={"lat": lat, "lon": lon},
        isochrones=[
            IsochronePolygon(
                minutes=int(row["minutes"]),
                geometry=row.geometry.__geo_interface__,
            )
            for _, row in isochrones_wgs.sort_values("minutes").iterrows()
        ],
        pois=collect_pois_by_isochrone(pois, isochrones_metric, parsed_categories),
    )
