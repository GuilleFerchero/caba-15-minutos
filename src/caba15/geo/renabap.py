"""Carga y filtrado de barrios populares del ReNaBaP.

El cache guarda solo los barrios de la Ciudad Autónoma de Buenos Aires para que
el export estático sea liviano. La fuente oficial es el GeoJSON del Registro
Nacional de Barrios Populares (SISU).
"""

from __future__ import annotations

import logging
import unicodedata
from pathlib import Path
from typing import Any

import geopandas as gpd

from caba15.config import load_config, resolve_path

logger = logging.getLogger(__name__)

CABA_PROVINCE = "Ciudad Autónoma de Buenos Aires"
REQUIRED_COLUMNS = (
    "id_renabap",
    "nombre_barrio",
    "provincia",
    "departamento",
    "localidad",
    "familias_aproximadas",
)


def renabap_path() -> Path:
    """Devuelve la ruta absoluta del cache de barrios populares."""
    return resolve_path(load_config().rutas.renabap)


def _normalize(value: Any) -> str:
    """Quita acentos y pasa a minúsculas para comparar provincias."""
    text = unicodedata.normalize("NFKD", str(value or ""))
    return text.encode("ascii", "ignore").decode("ascii").lower().strip()


def is_caba_province(value: Any) -> bool:
    """Indica si el nombre de provincia corresponde a la Ciudad de Buenos Aires."""
    return "ciudad" in _normalize(value)


def filter_caba(feature_collection: dict[str, Any]) -> dict[str, Any]:
    """Devuelve una FeatureCollection solo con los barrios de CABA."""
    features = [
        feature
        for feature in feature_collection.get("features", [])
        if isinstance(feature, dict)
        and isinstance(feature.get("properties"), dict)
        and is_caba_province(feature["properties"].get("provincia"))
    ]
    return {"type": "FeatureCollection", "features": features}


def load_renabap() -> gpd.GeoDataFrame:
    """Carga el cache de barrios populares y valida su esquema.

    Raises:
        FileNotFoundError: Si no existe el cache; hay que correr
            ``scripts/download_renabap.py``.
        ValueError: Si faltan columnas o no quedan geometrías válidas.
    """
    path = renabap_path()
    if not path.exists():
        raise FileNotFoundError(
            f"No existe el cache de barrios populares en {path}. "
            "Ejecutá 'python scripts/download_renabap.py' primero."
        )
    barrios = gpd.read_file(path)
    missing = sorted(set(REQUIRED_COLUMNS) - set(barrios.columns))
    if missing:
        raise ValueError(f"Barrios populares sin columnas requeridas: {missing}")
    if barrios.crs is None:
        barrios = barrios.set_crs("EPSG:4326")
    barrios = barrios.to_crs("EPSG:4326")
    barrios = barrios[barrios["provincia"].map(is_caba_province)]
    barrios = barrios[barrios.geometry.notna() & ~barrios.geometry.is_empty]
    if barrios.empty:
        raise ValueError(f"El cache {path} no tiene barrios de CABA.")
    logger.info("Barrios populares de CABA cargados: %s", len(barrios))
    return barrios.copy()
