"""Carga y construcción de paradas de colectivo desde el CSV oficial de CABA."""

from __future__ import annotations

import json
import logging
from functools import lru_cache
from pathlib import Path
from typing import Any

import geopandas as gpd
import pandas as pd
from shapely.geometry import Point

from caba15.config import load_config, resolve_path

logger = logging.getLogger(__name__)

LINE_COLUMNS = [f"L{i}" for i in range(1, 7)]
SENTIDO_MAP = {"I": "Ida", "V": "Vuelta"}


class BusStopsNotFoundError(FileNotFoundError):
    """Se lanza cuando el cache de paradas de colectivo no existe."""


def bus_stops_path() -> Path:
    """Devuelve la ruta absoluta del GeoPackage de paradas de colectivo."""
    return resolve_path(load_config().rutas.bus_stops)


def _sentido(value: Any) -> str | None:
    """Normaliza el sentido I/V del CSV a 'Ida' o 'Vuelta'."""
    if not isinstance(value, str):
        return None
    return SENTIDO_MAP.get(value.strip().upper())


def _linea(value: Any) -> str | None:
    """Normaliza el número de línea (puede venir como texto o float)."""
    if pd.isna(value):
        return None
    try:
        return str(int(float(value)))
    except (TypeError, ValueError):
        text = str(value).strip()
        return text or None


def _lineas(row: pd.Series) -> list[dict[str, str]]:
    """Extrae las líneas y sentidos de una fila del CSV."""
    result: list[dict[str, str]] = []
    for column in LINE_COLUMNS:
        linea = _linea(row.get(column))
        if not linea:
            continue
        item: dict[str, str] = {"linea": linea}
        sentido = _sentido(row.get(f"l{column[1:]}_sen"))
        if sentido:
            item["sentido"] = sentido
        result.append(item)
    return result


def build_bus_stops(csv_path: Path, bbox: list[float] | None = None) -> gpd.GeoDataFrame:
    """Construye el GeoDataFrame de paradas desde el CSV de CABA.

    Args:
        csv_path: Ruta al CSV "Colectivos: paradas".
        bbox: ``[sur, oeste, norte, este]`` opcional para filtrar.

    Returns:
        GeoDataFrame en EPSG:4326 con ``nombre``, ``props`` y ``geometry``.
    """
    df = pd.read_csv(csv_path, encoding="utf-8-sig")
    df["lat"] = pd.to_numeric(df["coord_Y"], errors="coerce")
    df["lon"] = pd.to_numeric(df["coord_X"], errors="coerce")
    df = df.dropna(subset=["lat", "lon"])

    if bbox:
        south, west, north, east = bbox
        df = df[df["lat"].between(south, north) & df["lon"].between(west, east)]

    records = [
        {
            "nombre": str(row["DIRECCION"]).strip() if pd.notna(row["DIRECCION"]) else None,
            "props": json.dumps({"lineas": _lineas(row)}, ensure_ascii=False),
            "geometry": Point(float(row["lon"]), float(row["lat"])),
        }
        for _, row in df.iterrows()
    ]
    if not records:
        raise ValueError("El CSV de paradas no tiene filas válidas.")

    gdf = gpd.GeoDataFrame(records, geometry="geometry", crs="EPSG:4326")
    logger.info("Paradas de colectivo construidas: %s", len(gdf))
    return gdf


@lru_cache(maxsize=1)
def load_bus_stops() -> gpd.GeoDataFrame:
    """Carga las paradas de colectivo cacheadas (vacío si no existe el cache)."""
    path = bus_stops_path()
    if not path.exists():
        logger.warning(
            "No existen las paradas de colectivo en %s. "
            "Ejecutá 'python scripts/download_bus_stops.py' para generarlas.",
            path,
        )
        return gpd.GeoDataFrame(
            columns=["nombre", "props", "geometry"],
            geometry="geometry",
            crs="EPSG:4326",
        )
    logger.info("Cargando paradas de colectivo desde %s", path)
    return gpd.read_file(path)
