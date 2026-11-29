"""Carga y filtrado de puntos de interés (POIs) desde el cache local."""

from __future__ import annotations

import logging
from functools import lru_cache
from pathlib import Path
from typing import Any

import geopandas as gpd
from shapely.geometry.base import BaseGeometry

from caba15.config import load_config, resolve_path

logger = logging.getLogger(__name__)


class PoisNotFoundError(FileNotFoundError):
    """Se lanza cuando el cache de POIs no existe."""


def pois_path() -> Path:
    """Devuelve la ruta absoluta del GeoPackage de POIs."""
    return resolve_path(load_config().rutas.pois)


@lru_cache(maxsize=1)
def load_pois() -> gpd.GeoDataFrame:
    """Carga todos los POIs cacheados con su categoría (cacheado)."""
    path = pois_path()
    if not path.exists():
        raise PoisNotFoundError(
            f"No existen los POIs en {path}. "
            "Ejecutá 'python scripts/download_pois.py' primero."
        )
    logger.info("Cargando POIs desde %s", path)
    return gpd.read_file(path)


def filter_pois_within(
    pois: gpd.GeoDataFrame,
    polygon: BaseGeometry,
    categories: list[str] | None = None,
) -> gpd.GeoDataFrame:
    """Devuelve los POIs dentro de un polígono, opcionalmente por categoría.

    Ambos objetos deben compartir el mismo CRS.
    """
    selected = pois
    if categories and "categoria" in pois.columns:
        selected = pois[pois["categoria"].isin(categories)]
    return selected[selected.within(polygon)]


def collect_pois_by_isochrone(
    pois: gpd.GeoDataFrame,
    isochrones: gpd.GeoDataFrame,
) -> dict[str, list[dict[str, Any]]]:
    """Agrupa POIs por categoría y anota el primer minuto que los alcanza.

    Args:
        pois: POIs con columnas ``categoria`` y ``nombre``.
        isochrones: Polígonos en el CRS métrico con columna ``minutes``.

    Returns:
        Diccionario por categoría con features listas para el contrato de la
        API. Cada POI incluye en ``props`` el minuto mínimo que lo contiene.
    """
    config = load_config()
    projected = pois.to_crs(isochrones.crs).copy()
    # Se clasifica por el punto representativo, igual que el marcador dibujado.
    projected["geometry"] = projected.geometry.representative_point()

    # Índice de POI -> primer minuto de isocrona que lo contiene.
    assigned: dict[int, int] = {}
    for _, isochrone in isochrones.sort_values("minutes").iterrows():
        inside = projected[projected.within(isochrone.geometry)]
        for index in inside.index:
            assigned.setdefault(index, int(isochrone["minutes"]))

    result: dict[str, list[dict[str, Any]]] = {
        categoria: [] for categoria in config.categorias_poi
    }
    if not assigned:
        return result

    selected = projected.loc[list(assigned)].copy()
    selected["minutos"] = [assigned[index] for index in selected.index]
    selected_wgs = selected.to_crs(config.crs_geografico)

    for _, row in selected_wgs.iterrows():
        categoria = str(row["categoria"])
        nombre = row["nombre"] if isinstance(row["nombre"], str) else None
        result.setdefault(categoria, []).append(
            {
                "nombre": nombre,
                "categoria": categoria,
                "lat": float(row.geometry.y),
                "lon": float(row.geometry.x),
                "props": {"minutos": int(row["minutos"])},
            }
        )
    return result
