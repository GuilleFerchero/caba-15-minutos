"""Recorridos oficiales de colectivos de AMBA y CABA.

Fuentes:
- ``datos.gob.ar`` / Secretaría de Transporte: KML de recorridos de colectivos
  AMBA (jurisdicción nacional, CC-BY-4.0).
- Buenos Aires Data: GeoJSON "Colectivos: recorridos" (CC-BY-2.5-AR), que
  aporta las líneas que no están en el KML (por ejemplo ``EBUS``).
"""

from __future__ import annotations

import logging
import xml.etree.ElementTree as ET
from functools import lru_cache
from pathlib import Path
from typing import Any

import geopandas as gpd
import pandas as pd
from shapely.geometry import LineString

from caba15.config import load_config, resolve_path

logger = logging.getLogger(__name__)

KML_NS = "{http://www.opengis.net/kml/2.2}"
SENTIDO_MAP = {
    "IDA": "Ida",
    "VUELTA": "Vuelta",
    "I": "Ida",
    "V": "Vuelta",
}
EMPTY_COLUMNS = ["linea", "recorrido", "sentido", "empresa", "fuente", "geometry"]
# El GeoJSON de CABA no informa la empresa; sus líneas (hoy solo EBUS) son
# operadas por el Gobierno de la Ciudad.
CABA_EMPRESA = "GCBA"


class BusRoutesNotFoundError(FileNotFoundError):
    """Se lanza cuando el cache de recorridos de colectivo no existe."""


def bus_routes_path() -> Path:
    """Devuelve la ruta absoluta del GeoPackage de recorridos."""
    return resolve_path(load_config().rutas.bus_routes)


def normalize_line(value: Any) -> str | None:
    """Normaliza el número de línea: quita ceros a la izquierda y espacios."""
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    text = str(value).strip()
    if not text or text.lower() == "nan":
        return None
    try:
        return str(int(float(text)))
    except (TypeError, ValueError):
        return text.upper()


def _sentido(value: Any) -> str:
    """Normaliza el sentido a 'Ida' o 'Vuelta' (cadena vacía si no se reconoce)."""
    if value is None:
        return ""
    text = str(value).strip().upper()
    return SENTIDO_MAP.get(text, "")


def _parse_coordinates(text: str) -> list[tuple[float, float]]:
    """Convierte una cadena KML ``lon,lat[,z] ...`` en pares de floats."""
    points: list[tuple[float, float]] = []
    for token in text.split():
        parts = token.split(",")
        if len(parts) < 2:
            continue
        try:
            points.append((float(parts[0]), float(parts[1])))
        except ValueError:
            continue
    return points


def _parse_kml(path: Path) -> gpd.GeoDataFrame:
    """Lee un KML de recorridos y devuelve filas normalizadas (EPSG:4326)."""
    root = ET.parse(path).getroot()
    records: list[dict[str, Any]] = []
    for placemark in root.iter(f"{KML_NS}Placemark"):
        props = {
            item.attrib.get("name", ""): (item.text or "").strip()
            for item in placemark.iter(f"{KML_NS}SimpleData")
        }
        linea = normalize_line(props.get("Linea"))
        if not linea:
            continue
        for coords_el in placemark.findall(f".//{KML_NS}LineString/{KML_NS}coordinates"):
            points = _parse_coordinates(coords_el.text or "")
            if len(points) < 2:
                continue
            records.append(
                {
                    "linea": linea,
                    "recorrido": str(props.get("Recorrido", "")).strip() or "A",
                    "sentido": _sentido(props.get("Sentido")),
                    "empresa": str(props.get("Razon_soci", "")).strip() or None,
                    "fuente": "amba",
                    "geometry": LineString(points),
                }
            )
    if not records:
        raise ValueError(f"{path.name}: no se encontraron recorridos KML válidos.")
    return gpd.GeoDataFrame(records, geometry="geometry", crs="EPSG:4326")


def _parse_caba_geojson(path: Path) -> gpd.GeoDataFrame:
    """Lee el GeoJSON de recorridos de Buenos Aires Data y lo normaliza."""
    frame = gpd.read_file(path)
    if frame.crs is None:
        frame = frame.set_crs("EPSG:4326")
    frame = frame.to_crs("EPSG:4326")
    records: list[dict[str, Any]] = []
    for row in frame.itertuples():
        geometry = row.geometry
        if geometry is None or geometry.is_empty:
            continue
        if geometry.geom_type not in ("LineString", "MultiLineString"):
            continue
        linea = normalize_line(getattr(row, "linea", None))
        if not linea:
            continue
        records.append(
            {
                "linea": linea,
                "recorrido": str(getattr(row, "recorrido", "") or "").strip() or "A",
                "sentido": _sentido(getattr(row, "sentido", None)),
                "empresa": str(getattr(row, "empresa", "") or "").strip() or CABA_EMPRESA,
                "fuente": "caba",
                "geometry": geometry,
            }
        )
    if not records:
        raise ValueError(f"{path.name}: no se encontraron recorridos válidos.")
    return gpd.GeoDataFrame(records, geometry="geometry", crs="EPSG:4326")


def _validate(routes: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Valida columnas, geometrías y duplicados de los recorridos."""
    missing = [
        column for column in ("linea", "recorrido", "sentido") if column not in routes.columns
    ]
    if missing:
        raise ValueError(f"Recorridos sin columnas requeridas: {missing}")

    routes = routes.copy()
    if "empresa" not in routes.columns:
        routes["empresa"] = None
    routes["linea"] = routes["linea"].map(normalize_line)
    routes = routes[routes["linea"].notna()].copy()
    routes = routes[
        routes.geometry.notna()
        & ~routes.geometry.is_empty
        & routes.geometry.geom_type.isin(["LineString", "MultiLineString"])
    ].copy()
    routes["geometry"] = routes.geometry.make_valid()
    invalid = routes.geometry.geom_type.isin(["LineString", "MultiLineString"])
    if not invalid.all():
        routes = routes[invalid].copy()

    before = len(routes)
    routes = routes.drop_duplicates(subset=["linea", "recorrido", "sentido"], keep="first")
    if before != len(routes):
        logger.info("Recorridos duplicados descartados: %s", before - len(routes))

    if routes.empty:
        raise ValueError("No quedaron recorridos válidos después de validar.")
    return routes.reset_index(drop=True)


def build_bus_routes(amba_kml: Path, caba_geojson: Path | None = None) -> gpd.GeoDataFrame:
    """Combina los recorridos de AMBA (KML) con las líneas solo-CABA.

    Se prioriza el KML de AMBA y del GeoJSON de CABA solo se agregan las líneas
    que no aparecen en el KML.

    Args:
        amba_kml: Ruta al KML de recorridos de AMBA.
        caba_geojson: Ruta opcional al GeoJSON de recorridos de Buenos Aires Data.

    Returns:
        GeoDataFrame en EPSG:4326 con ``linea``, ``recorrido``, ``sentido``,
        ``empresa``, ``fuente`` y ``geometry`` (líneas).
    """
    amba = _validate(_parse_kml(amba_kml))
    frames = [amba]

    if caba_geojson is not None and Path(caba_geojson).exists():
        caba = _parse_caba_geojson(Path(caba_geojson))
        caba = caba[~caba["linea"].isin(set(amba["linea"]))]
        if not caba.empty:
            frames.append(_validate(caba))

    routes = gpd.GeoDataFrame(
        pd.concat(frames, ignore_index=True),
        geometry="geometry",
        crs="EPSG:4326",
    )
    logger.info(
        "Recorridos de colectivo: %s trayectos, %s líneas.",
        len(routes),
        routes["linea"].nunique(),
    )
    return routes


@lru_cache(maxsize=1)
def load_bus_routes() -> gpd.GeoDataFrame:
    """Carga los recorridos cacheados (vacío si no existe el GeoPackage)."""
    path = bus_routes_path()
    if not path.exists():
        logger.warning(
            "No existen los recorridos de colectivo en %s. "
            "Ejecutá 'python scripts/download_bus_routes.py' para generarlos.",
            path,
        )
        return gpd.GeoDataFrame(columns=EMPTY_COLUMNS, geometry="geometry", crs="EPSG:4326")
    logger.info("Cargando recorridos de colectivo desde %s", path)
    routes = gpd.read_file(path)
    if routes.crs is None:
        routes = routes.set_crs("EPSG:4326")
    return routes.to_crs("EPSG:4326")
