"""Carga y filtrado de puntos de interés (POIs) desde el cache local."""

from __future__ import annotations

import logging
from pathlib import Path

import geopandas as gpd
from shapely.geometry.base import BaseGeometry

from caba15.config import load_config, resolve_path

logger = logging.getLogger(__name__)


class PoisNotFoundError(FileNotFoundError):
    """Se lanza cuando el cache de POIs no existe."""


def pois_path() -> Path:
    """Devuelve la ruta absoluta del GeoPackage de POIs."""
    return resolve_path(load_config().rutas.pois)


def load_pois() -> gpd.GeoDataFrame:
    """Carga todos los POIs cacheados con su categoría."""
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
