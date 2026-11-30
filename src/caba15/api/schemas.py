"""Modelos Pydantic del contrato de la API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Respuesta del endpoint de salud."""

    status: Literal["ok"] = "ok"


class PoiCategoryInfo(BaseModel):
    """Metadatos de una categoría de POI para el panel y el mapa."""

    key: str
    etiqueta: str
    icono: str
    color: str


class PoiFeature(BaseModel):
    """Punto de interés listo para dibujar en Leaflet."""

    nombre: str | None = None
    categoria: str
    lat: float
    lon: float
    props: dict[str, Any] = Field(default_factory=dict)


class IsochronePolygon(BaseModel):
    """Polígono de una isocrona expresado como geometría GeoJSON."""

    minutes: int
    geometry: dict[str, Any]


class IsochroneResponse(BaseModel):
    """Contrato completo: isocronas y POIs por categoría."""

    origin: dict[str, float]
    isochrones: list[IsochronePolygon]
    pois: dict[str, list[PoiFeature]]
