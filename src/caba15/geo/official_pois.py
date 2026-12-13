"""Carga de POIs oficiales de Buenos Aires Data y merge con OSM."""

from __future__ import annotations

import difflib
import logging
import re
import unicodedata
from pathlib import Path
from typing import Any

import geopandas as gpd
import pandas as pd

from caba15.config import load_config, resolve_path

logger = logging.getLogger(__name__)

MERGE_DISTANCE_M = 50.0
NAME_SIMILARITY = 0.6


def official_pois_path() -> Path:
    """Devuelve la ruta absoluta del GeoPackage de POIs oficiales."""
    return resolve_path(load_config().rutas.gcba_pois)


def load_official_pois() -> gpd.GeoDataFrame:
    """Carga los POIs oficiales cacheados.

    Si el archivo no existe devuelve un GeoDataFrame vacío para que el merge sea
    transparente y la app siga funcionando solo con OSM.
    """
    path = official_pois_path()
    if not path.exists():
        logger.info("Sin POIs oficiales en %s; se usa solo OSM.", path)
        return gpd.GeoDataFrame(
            columns=["categoria", "nombre", "props", "geometry"],
            geometry="geometry",
            crs="EPSG:4326",
        )
    logger.info("Cargando POIs oficiales desde %s", path)
    frame = gpd.read_file(path)
    if "props" not in frame.columns:
        frame["props"] = None
    return frame


def _norm(value: Any) -> str:
    """Normaliza texto para comparar nombres de POIs."""
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    text = str(value)
    text = unicodedata.normalize("NFKD", text)
    text = text.encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def _name_similarity(a: Any, b: Any) -> float:
    """Similitud entre dos nombres normalizados en el rango [0, 1]."""
    left, right = _norm(a), _norm(b)
    if not left and not right:
        return 1.0
    if not left or not right:
        return 0.0
    return difflib.SequenceMatcher(None, left, right).ratio()


def merge_with_osm(
    osm: gpd.GeoDataFrame,
    official: gpd.GeoDataFrame,
    distance_m: float = MERGE_DISTANCE_M,
    name_similarity: float = NAME_SIMILARITY,
) -> gpd.GeoDataFrame:
    """Suma los POIs oficiales que no duplican un POI de OSM.

    Un POI oficial se descarta si existe otro de la misma categoría a menos de
    ``distance_m`` metros y con nombres similares. Los polígonos se comparan por
    su punto representativo, igual que en la exportación estática.

    Args:
        osm: POIs de OSM con columnas ``categoria``, ``nombre`` y ``geometry``.
        official: POIs oficiales con el mismo esquema.
        distance_m: Distancia máxima para considerar un duplicado.
        name_similarity: Similitud mínima de nombres para considerar un duplicado.

    Returns:
        GeoDataFrame con OSM más los oficiales que aportan cobertura nueva.
    """
    if official is None or official.empty:
        return osm

    official = official.copy()
    official["geometry"] = official.geometry.representative_point()
    official["fuente"] = "gcba"

    osm = osm.copy()
    if "props" not in osm.columns:
        osm["props"] = None
    if "fuente" not in osm.columns:
        osm["fuente"] = "osm"

    if osm.empty:
        return official

    metric = load_config().crs_metrico
    official_m = official.to_crs(metric)
    osm_m = osm.to_crs(metric)
    duplicates = pd.Series(False, index=official.index)

    for categoria in official["categoria"].dropna().unique():
        off_cat = official_m[official_m["categoria"] == categoria]
        osm_cat = osm_m[osm_m["categoria"] == categoria]
        if off_cat.empty or osm_cat.empty:
            continue

        joined = gpd.sjoin_nearest(
            off_cat[["geometry", "nombre"]],
            osm_cat[["geometry", "nombre"]],
            how="left",
            max_distance=distance_m,
            distance_col="_dist",
        )
        if joined.empty:
            continue

        joined["_sim"] = [
            _name_similarity(left, right)
            for left, right in zip(
                joined["nombre_left"], joined["nombre_right"], strict=False
            )
        ]
        matched = joined[joined["_sim"] >= name_similarity]
        duplicates.loc[matched.index.unique()] = True

    kept = official.loc[~duplicates]
    logger.info(
        "POIs oficiales: %s descartados por duplicar OSM, %s sumados.",
        int(duplicates.sum()),
        len(kept),
    )
    return gpd.GeoDataFrame(
        pd.concat([osm, kept], ignore_index=True),
        geometry="geometry",
        crs=osm.crs,
    )
