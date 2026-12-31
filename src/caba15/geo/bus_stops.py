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


def _line_sort_key(linea: str) -> tuple[int, int | str]:
    """Ordena líneas numéricas por valor y el resto alfabéticamente."""
    return (0, int(linea)) if linea.isdigit() else (1, linea)


def _parse_lineas(raw: Any) -> list[dict[str, str]]:
    """Parsea el JSON de ``props`` y devuelve la lista de líneas."""
    if not isinstance(raw, str) or not raw.strip():
        return []
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return []
    lineas = parsed.get("lineas") if isinstance(parsed, dict) else None
    if not isinstance(lineas, list):
        return []
    return [item for item in lineas if isinstance(item, dict) and item.get("linea")]


def merge_bus_stops(
    stops: gpd.GeoDataFrame,
    threshold_m: float = 60.0,
) -> gpd.GeoDataFrame:
    """Agrupa postes cercanos que comparten al menos una línea en una parada lógica.

    Resuelve el caso de una avenida con una línea que va por una mano y vuelve
    por la otra: los dos postes (a pocos metros) quedan en un único marcador con
    los sentidos de cada línea. Postes de líneas distintas o de calles apareadas
    (a más de ``threshold_m``) no se fusionan.

    Args:
        stops: GeoDataFrame con ``nombre``, ``props`` (JSON con ``lineas``) y
            geometría de puntos en EPSG:4326.
        threshold_m: Distancia máxima en metros entre postes para fusionarlos.

    Returns:
        GeoDataFrame con el mismo esquema; la geometría de cada grupo es el
        centroide métrico de sus postes y ``nombre`` el del poste con más líneas.
    """
    if stops is None or stops.empty:
        if isinstance(stops, gpd.GeoDataFrame):
            return stops.copy()
        return gpd.GeoDataFrame(
            columns=["nombre", "props", "geometry"],
            geometry="geometry",
            crs="EPSG:4326",
        )
    if "nombre" not in stops.columns:
        raise ValueError("Las paradas deben tener la columna 'nombre'.")

    config = load_config()
    metric = stops.to_crs(config.crs_metrico).reset_index(drop=True)
    parsed = [_parse_lineas(value) for value in metric.get("props", [None] * len(metric))]
    line_sets = [{str(item["linea"]) for item in items} for items in parsed]

    xs = metric.geometry.x.to_numpy()
    ys = metric.geometry.y.to_numpy()
    count = len(metric)
    parent = list(range(count))

    def find(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    def union(left: int, right: int) -> None:
        root_left, root_right = find(left), find(right)
        if root_left != root_right:
            parent[root_right] = root_left

    if threshold_m > 0:
        buckets: dict[tuple[int, int], list[int]] = {}
        for index, (x, y) in enumerate(zip(xs, ys, strict=True)):
            buckets.setdefault((int(x // threshold_m), int(y // threshold_m)), []).append(index)
        threshold_sq = threshold_m**2
        for index, (x, y) in enumerate(zip(xs, ys, strict=True)):
            bucket_x, bucket_y = int(x // threshold_m), int(y // threshold_m)
            candidates: list[int] = []
            for offset_x in (-1, 0, 1):
                for offset_y in (-1, 0, 1):
                    candidates.extend(buckets.get((bucket_x + offset_x, bucket_y + offset_y), ()))
            for other in candidates:
                if other <= index:
                    continue
                if not (line_sets[index] & line_sets[other]):
                    continue
                if (x - xs[other]) ** 2 + (y - ys[other]) ** 2 <= threshold_sq:
                    union(index, other)

    groups: dict[int, list[int]] = {}
    for index in range(count):
        groups.setdefault(find(index), []).append(index)

    records: list[dict[str, Any]] = []
    for members in groups.values():
        merged: dict[tuple[str, str], dict[str, str]] = {}
        for index in members:
            for item in parsed[index]:
                linea = str(item["linea"])
                sentido = str(item.get("sentido", ""))
                merged[(linea, sentido)] = {"linea": linea, "sentido": sentido}
        lineas = [
            merged[key] for key in sorted(merged, key=lambda key: (_line_sort_key(key[0]), key[1]))
        ]
        representative = max(members, key=lambda index: (len(parsed[index]), -index))
        raw_name = metric.iloc[representative].get("nombre")
        records.append(
            {
                "nombre": raw_name if isinstance(raw_name, str) else None,
                "props": json.dumps({"lineas": lineas}, ensure_ascii=False),
                "geometry": Point(
                    float(xs[members].mean()),
                    float(ys[members].mean()),
                ),
            }
        )

    result = gpd.GeoDataFrame(records, geometry="geometry", crs=config.crs_metrico)
    merged_stops = result.to_crs(config.crs_geografico)
    logger.info(
        "Paradas de colectivo: %s postes -> %s paradas lógicas (umbral %.0f m)",
        count,
        len(merged_stops),
        threshold_m,
    )
    return merged_stops


def build_bus_stops(csv_path: Path, bbox: list[float] | None = None) -> gpd.GeoDataFrame:
    """Construye el GeoDataFrame de paradas desde el CSV de CABA.

    Args:
        csv_path: Ruta al CSV "Colectivos: paradas".
        bbox: ``[sur, oeste, norte, este]`` opcional para filtrar.

    Returns:
        GeoDataFrame en EPSG:4326 con ``nombre``, ``props`` y ``geometry``.
    """
    df = pd.read_csv(csv_path, encoding="utf-8-sig")
    # El CSV oficial cambió los encabezados de ``coord_X``/``coord_Y`` a
    # ``Coord_X``/``Coord_Y``; se resuelven sin distinguir mayúsculas.
    columns = {str(column).strip().lower(): column for column in df.columns}
    for required in ("coord_x", "coord_y", "direccion"):
        if required not in columns:
            raise ValueError(f"El CSV de paradas no tiene la columna {required}.")
    lon_col, lat_col = columns["coord_x"], columns["coord_y"]
    df["lat"] = pd.to_numeric(df[lat_col], errors="coerce")
    df["lon"] = pd.to_numeric(df[lon_col], errors="coerce")
    df = df.dropna(subset=["lat", "lon"])

    if bbox:
        south, west, north, east = bbox
        df = df[df["lat"].between(south, north) & df["lon"].between(west, east)]

    records = [
        {
            "nombre": str(row[columns["direccion"]]).strip()
            if pd.notna(row[columns["direccion"]])
            else None,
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
    """Carga las paradas cacheadas y las agrupa en paradas lógicas.

    El cache guarda los postes del CSV oficial; al cargarlos se fusionan los
    postes cercanos que comparten línea según
    ``config.colectivos.distancia_parada_logica_m``.
    """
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
    stops = gpd.read_file(path)
    return merge_bus_stops(stops, threshold_m=load_config().colectivos.distancia_parada_logica_m)
