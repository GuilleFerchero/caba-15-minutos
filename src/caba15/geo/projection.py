"""Utilidades de reproyección entre coordenadas geográficas y métricas."""

from __future__ import annotations

from functools import lru_cache

import geopandas as gpd
from pyproj import Transformer

from caba15.config import load_config


def to_metric(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Reproyecta un GeoDataFrame al CRS métrico configurado (UTM 21S)."""
    if gdf.crs is None:
        raise ValueError("El GeoDataFrame no tiene CRS definido.")
    return gdf.to_crs(load_config().crs_metrico)


def to_wgs84(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Reproyecta un GeoDataFrame a EPSG:4326 para exportar a Leaflet."""
    if gdf.crs is None:
        raise ValueError("El GeoDataFrame no tiene CRS definido.")
    return gdf.to_crs(load_config().crs_geografico)


@lru_cache(maxsize=4)
def _transformer(from_crs: str, to_crs: str) -> Transformer:
    """Devuelve un Transformer cacheado para el par de CRS indicado."""
    return Transformer.from_crs(from_crs, to_crs, always_xy=True)


def project_point(lon: float, lat: float) -> tuple[float, float]:
    """Proyecta un punto geográfico (lon, lat) al CRS métrico configurado."""
    config = load_config()
    return _transformer(config.crs_geografico, config.crs_metrico).transform(lon, lat)
