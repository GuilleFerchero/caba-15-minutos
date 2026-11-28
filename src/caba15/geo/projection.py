"""Utilidades de reproyección entre coordenadas geográficas y métricas."""

from __future__ import annotations

import geopandas as gpd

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
