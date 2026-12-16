"""Exportación estática de isocronas y POIs para publicar sin backend.

El módulo recorre una grilla regular sobre la red peatonal de CABA, calcula la
isocrona caminable de cada celda y escribe archivos JSON listos para servir con
cualquier hosting estático (GitHub Pages, Vercel, etc.).

Estructura de salida (por defecto en ``static/data``)::

    grid.json               # celdas: [lat, lon, chunk] y metadatos
    categorias.json         # etiqueta, icono y color de cada categoría
    chunks/iso_<fila>_<col>.json
    pois/<categoria>.json

Los conteos por categoría se guardan junto a cada polígono para que el gráfico
de proporciones se dibuje sin descargar los POIs.
"""

from __future__ import annotations

import colorsys
import hashlib
import json
import logging
import math
import shutil
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import geopandas as gpd
import networkx as nx
import numpy as np
import pandas as pd
import shapely
from pyproj import Transformer
from shapely.geometry import MultiPoint, Point, mapping
from shapely.strtree import STRtree

from caba15.config import AppConfig, load_config, resolve_path
from caba15.geo.bus_routes import load_bus_routes
from caba15.geo.bus_stops import load_bus_stops
from caba15.geo.graph import load_routing_graph
from caba15.geo.isochrones import walking_radius_m
from caba15.geo.pois import load_pois
from caba15.geo.renabap import load_renabap
from caba15.livery import line_livery

logger = logging.getLogger(__name__)

DEFAULT_OUTPUT_DIR = "static/data"
COORD_DIGITS = 6
COORD_DIGITS_ROUTES = 5
COORD_DIGITS_RENABAP = 5
RENABAP_SIMPLIFY_M = 15.0
ROUTE_COLOR_FALLBACK = "#6a1b9a"
COMPANY_SATURATION = 0.62
COMPANY_LIGHTNESS = 0.42


class _NodeIndex:
    """Índice espacial por buckets para encontrar el nodo peatonal más cercano.

    Se evita ``scipy`` (dependencia opcional de OSMnx) y se aprovecha que la red
    de CABA es densa: en la mayoría de las consultas alcanza con el bucket
    propio del punto.
    """

    def __init__(self, graph: Any, bucket_m: float = 100.0) -> None:
        self.bucket_m = bucket_m
        nodes = list(graph.nodes)
        self.ids = nodes
        self.xs = np.fromiter((graph.nodes[node]["x"] for node in nodes), dtype=float)
        self.ys = np.fromiter((graph.nodes[node]["y"] for node in nodes), dtype=float)
        self.buckets: dict[tuple[int, int], list[int]] = {}
        for position, (x, y) in enumerate(zip(self.xs, self.ys, strict=True)):
            key = (math.floor(x / bucket_m), math.floor(y / bucket_m))
            self.buckets.setdefault(key, []).append(position)

    @property
    def bounds(self) -> tuple[float, float, float, float]:
        """Devuelve ``(xmin, ymin, xmax, ymax)`` en el CRS métrico."""
        return (
            float(self.xs.min()),
            float(self.ys.min()),
            float(self.xs.max()),
            float(self.ys.max()),
        )

    def nearest(self, x: float, y: float) -> tuple[Any, float]:
        """Devuelve ``(id_nodo, distancia)`` del nodo más cercano a ``(x, y)``."""
        bucket_x = math.floor(x / self.bucket_m)
        bucket_y = math.floor(y / self.bucket_m)
        best_position: int | None = None
        best_distance_sq = math.inf
        ring = 0
        while True:
            for offset_x in range(-ring, ring + 1):
                for offset_y in range(-ring, ring + 1):
                    if max(abs(offset_x), abs(offset_y)) != ring:
                        continue
                    bucket = self.buckets.get((bucket_x + offset_x, bucket_y + offset_y), ())
                    for position in bucket:
                        distance_sq = (self.xs[position] - x) ** 2 + (self.ys[position] - y) ** 2
                        if distance_sq < best_distance_sq:
                            best_distance_sq = distance_sq
                            best_position = position
            # Los anillos restantes están a una distancia >= ring * bucket.
            if best_position is not None and best_distance_sq <= (ring * self.bucket_m) ** 2:
                break
            ring += 1
            if ring > 10_000:  # pragma: no cover - salvaguarda ante un grafo vacío
                raise RuntimeError("No se encontró un nodo cercano en el grafo.")
        return self.ids[best_position], math.sqrt(best_distance_sq)


@dataclass(frozen=True)
class _GridCell:
    """Celda de la grilla con su nodo de red asociado."""

    index: int
    row: int
    col: int
    x: float
    y: float
    node: Any


@dataclass
class _PoiDataset:
    """POIs proyectados y su índice espacial para contar por polígono."""

    metric: gpd.GeoDataFrame
    tree: STRtree
    points: np.ndarray
    categories: np.ndarray
    category_order: list[str]


def _build_cells(
    index: _NodeIndex,
    cell_size_m: float,
    max_snap_m: float,
) -> tuple[list[_GridCell], int, int]:
    """Genera las celdas de la grilla que tienen red peatonal cerca."""
    xmin, ymin, xmax, ymax = index.bounds
    cols = max(1, math.ceil((xmax - xmin) / cell_size_m))
    rows = max(1, math.ceil((ymax - ymin) / cell_size_m))
    cells: list[_GridCell] = []
    cell_index = 0
    for row in range(rows):
        y = ymin + (row + 0.5) * cell_size_m
        for col in range(cols):
            x = xmin + (col + 0.5) * cell_size_m
            node, distance = index.nearest(x, y)
            if distance > max_snap_m:
                # Celdas sin red cercana (por ejemplo, sobre el río).
                continue
            cells.append(_GridCell(cell_index, row, col, x, y, node))
            cell_index += 1
    return cells, rows, cols


def _prepare_pois(pois: gpd.GeoDataFrame, config: AppConfig) -> _PoiDataset:
    """Proyecta los POIs, usa su punto representativo y arma el índice espacial."""
    metric = pois.to_crs(config.crs_metrico).copy()
    metric = metric[metric.geometry.notna() & ~metric.geometry.is_empty].copy()
    metric = metric.reset_index(drop=True)
    metric["geometry"] = metric.geometry.representative_point()

    points = metric.geometry.to_numpy()
    categories = (
        metric["categoria"].astype(str).to_numpy()
        if "categoria" in metric.columns
        else np.full(len(metric), "", dtype=object)
    )
    return _PoiDataset(
        metric=metric,
        tree=STRtree(points),
        points=points,
        categories=categories,
        category_order=list(config.categorias_poi),
    )


def _count_categories(dataset: _PoiDataset, polygon: Any) -> dict[str, int]:
    """Cuenta los POIs dentro del polígono agrupados por categoría."""
    # El predicado se evalúa como ``polygon.contains(punto)`` (input, tree).
    indices = dataset.tree.query(polygon, predicate="contains")
    if len(indices) == 0:
        return {}
    names, counts = np.unique(dataset.categories[indices], return_counts=True)
    counts_by_name = {
        str(name): int(count) for name, count in zip(names, counts, strict=True)
    }
    return {
        category: counts_by_name[category]
        for category in dataset.category_order
        if counts_by_name.get(category)
    }


def _polygon_for_node(
    graph: Any,
    node: Any,
    radius_m: float,
    concavity_ratio: float,
    simplify_m: float,
) -> Any:
    """Calcula el polígono de isocrona de un nodo y lo simplifica."""
    distances = nx.single_source_dijkstra_path_length(
        graph,
        node,
        cutoff=radius_m,
        weight="length",
    )
    reachable = list(distances)
    fallback = Point(graph.nodes[node]["x"], graph.nodes[node]["y"])

    if len(reachable) < 3:
        hull = fallback.buffer(50.0)
    else:
        points = MultiPoint(
            [(graph.nodes[candidate]["x"], graph.nodes[candidate]["y"]) for candidate in reachable]
        )
        hull = shapely.concave_hull(points, ratio=concavity_ratio)
        if hull.is_empty or hull.geom_type not in ("Polygon", "MultiPolygon"):
            hull = points.convex_hull
        if hull.geom_type not in ("Polygon", "MultiPolygon"):
            hull = fallback.buffer(50.0)

    if not hull.is_valid:
        hull = hull.buffer(0)

    simplified = hull.simplify(simplify_m, preserve_topology=True)
    if simplified.is_empty or simplified.geom_type not in ("Polygon", "MultiPolygon"):
        simplified = hull
    if not simplified.is_valid:
        simplified = simplified.buffer(0)
    return simplified


def _round_floats(value: Any, digits: int = COORD_DIGITS) -> Any:
    """Redondea recursivamente los flotantes de una estructura JSON."""
    if isinstance(value, float):
        return round(value, digits)
    if isinstance(value, (list, tuple)):
        return [_round_floats(item, digits) for item in value]
    if isinstance(value, dict):
        return {key: _round_floats(item, digits) for key, item in value.items()}
    return value


def _geometry_json(geometry: Any, transformer: Transformer) -> dict[str, Any]:
    """Convierte una geometría métrica en un GeoJSON redondeado en WGS84."""

    def _transform_coords(coords: np.ndarray) -> np.ndarray:
        x, y = transformer.transform(coords[:, 0], coords[:, 1])
        return np.column_stack((x, y))

    geographic = shapely.transform(geometry, _transform_coords)
    return _round_floats(mapping(geographic))


def _parse_props(raw: Any) -> dict[str, Any]:
    """Convierte el campo ``props`` (JSON en texto) en un diccionario."""
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            logger.warning("props inválidas: %r", raw)
            return {}
        if isinstance(parsed, dict):
            return parsed
    return {}


def _write_json(path: Path, payload: Any) -> None:
    """Escribe un JSON compacto de forma atómica."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    tmp.replace(path)


def _write_categories(config: AppConfig, output: Path) -> None:
    """Exporta la metadata de las categorías para el panel del frontend."""
    payload = [
        {
            "key": key,
            "etiqueta": definition.etiqueta,
            "icono": definition.icono,
            "color": definition.color,
        }
        for key, definition in config.categorias_poi.items()
    ]
    _write_json(output / "categorias.json", payload)


def _write_pois(dataset: _PoiDataset, config: AppConfig, output: Path) -> None:
    """Exporta un GeoJSON por categoría con nombre y props mínimas."""
    geographic = dataset.metric.to_crs(config.crs_geografico)
    nombres = geographic["nombre"] if "nombre" in geographic.columns else [None] * len(geographic)
    props = geographic["props"] if "props" in geographic.columns else [None] * len(geographic)

    for category in config.categorias_poi:
        subset = geographic[geographic["categoria"] == category]
        subset_nombres = [nombres[i] for i in subset.index]
        subset_props = [props[i] for i in subset.index]
        features = []
        for geometry, nombre, raw_props in zip(
            subset.geometry, subset_nombres, subset_props, strict=True
        ):
            properties: dict[str, Any] = {
                "nombre": nombre if isinstance(nombre, str) else None,
            }
            parsed = _parse_props(raw_props)
            if parsed:
                properties["props"] = parsed
            features.append(
                {
                    "type": "Feature",
                    "geometry": {
                        "type": "Point",
                        "coordinates": [
                            round(float(geometry.x), COORD_DIGITS),
                            round(float(geometry.y), COORD_DIGITS),
                        ],
                    },
                    "properties": properties,
                }
            )
        _write_json(
            output / "pois" / f"{category}.json",
            {"type": "FeatureCollection", "features": features},
        )
        logger.info("POIs exportados para %s: %s", category, len(features))


def _line_sort_key(linea: str) -> tuple[int, int | str]:
    """Ordena líneas numéricas por valor y el resto alfabéticamente."""
    return (0, int(linea)) if linea.isdigit() else (1, linea)


def company_color(empresa: str | None) -> str:
    """Devuelve un color estable por empresa operadora.

    No es la librea oficial (no existe un dato abierto de colores): se usa un
    tono derivado del nombre para que cada empresa tenga siempre el mismo color.
    """
    name = str(empresa or "").strip().upper()
    if not name:
        return ROUTE_COLOR_FALLBACK
    digest = hashlib.sha256(name.encode("utf-8")).digest()
    hue = int.from_bytes(digest[:4], "big") % 360 / 360
    red, green, blue = colorsys.hls_to_rgb(hue, COMPANY_LIGHTNESS, COMPANY_SATURATION)
    return f"#{round(red * 255):02x}{round(green * 255):02x}{round(blue * 255):02x}"


def _stop_sentidos(items: list[Any]) -> list[list[str]]:
    """Agrupa los sentidos de cada línea en códigos compactos ``I``, ``V`` o ``IV``."""
    grouped: dict[str, set[str]] = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        linea = str(item.get("linea", "")).strip()
        if not linea:
            continue
        sentido = str(item.get("sentido", "")).strip()
        code = "I" if sentido == "Ida" else "V" if sentido == "Vuelta" else ""
        grouped.setdefault(linea, set()).add(code)

    result: list[list[str]] = []
    for linea in sorted(grouped, key=_line_sort_key):
        codes = grouped[linea]
        compact = ("I" if "I" in codes else "") + ("V" if "V" in codes else "")
        result.append([linea, compact])
    return result


def _bus_stops_payload(stops: gpd.GeoDataFrame, config: AppConfig) -> list[list[Any]]:
    """Arma la lista compacta ``[lat, lon, nombre, [[linea, sentidos], ...]]``."""
    if stops is None or stops.empty:
        return []
    geographic = stops.to_crs(config.crs_geografico)
    names = geographic["nombre"] if "nombre" in geographic.columns else [None] * len(geographic)
    props = geographic["props"] if "props" in geographic.columns else [None] * len(geographic)
    records: list[list[Any]] = []
    for geometry, nombre, raw_props in zip(geographic.geometry, names, props, strict=True):
        if geometry is None or geometry.is_empty:
            continue
        lineas = _parse_props(raw_props).get("lineas", [])
        grouped = _stop_sentidos(lineas if isinstance(lineas, list) else [])
        if not grouped:
            continue
        records.append(
            [
                round(float(geometry.y), COORD_DIGITS),
                round(float(geometry.x), COORD_DIGITS),
                nombre if isinstance(nombre, str) else None,
                grouped,
            ]
        )
    records.sort(key=lambda item: (-item[0], item[1], item[2] or ""))
    return records


def _routes_payload(
    routes: gpd.GeoDataFrame,
    config: AppConfig,
    simplify_m: float,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Simplifica los trazados y arma el GeoJSON y el índice de líneas."""
    empty = ({"type": "FeatureCollection", "features": []}, {"lineas": {}})
    if routes is None or routes.empty:
        return empty

    metric = routes.to_crs(config.crs_metrico).copy()
    required = {"linea", "recorrido", "sentido", "geometry"}
    missing = sorted(required - set(metric.columns))
    if missing:
        raise ValueError(f"Recorridos sin columnas requeridas: {missing}")
    if "empresa" not in metric.columns:
        metric["empresa"] = ""
    metric = metric[metric.geometry.notna() & ~metric.geometry.is_empty]
    if simplify_m > 0:
        metric["geometry"] = metric.geometry.simplify(simplify_m, preserve_topology=False)
    metric = metric[
        metric.geometry.notna()
        & ~metric.geometry.is_empty
        & metric.geometry.geom_type.isin(["LineString", "MultiLineString"])
    ]

    geographic = metric.to_crs(config.crs_geografico)
    features: list[dict[str, Any]] = []
    index: dict[str, set[str]] = {}
    for row in geographic.itertuples():
        linea = "" if pd.isna(row.linea) else str(row.linea)
        if not linea:
            continue
        recorrido = "" if pd.isna(row.recorrido) else str(row.recorrido)
        sentido = "" if pd.isna(row.sentido) else str(row.sentido)
        empresa = "" if pd.isna(row.empresa) else str(row.empresa).strip()
        livery = line_livery(linea)
        if livery:
            color, banda, librea = livery
        else:
            # Sin librea cargada (hoy solo la línea 141): color por empresa.
            color, banda, librea = company_color(empresa), None, None
        features.append(
            {
                "type": "Feature",
                "properties": {
                    "linea": linea,
                    "recorrido": recorrido,
                    "sentido": sentido,
                    "empresa": empresa,
                    "color": color,
                    "banda": banda,
                    "librea": librea,
                },
                "geometry": _round_floats(mapping(row.geometry), COORD_DIGITS_ROUTES),
            }
        )
        index.setdefault(linea, set()).add(recorrido)

    lines = {
        linea: sorted(recorridos)
        for linea, recorridos in sorted(index.items(), key=lambda item: _line_sort_key(item[0]))
    }
    return {"type": "FeatureCollection", "features": features}, {"lineas": lines}


def export_colectivos_data(
    output_dir: Path | str = DEFAULT_OUTPUT_DIR,
    *,
    simplify_m: float | None = None,
    bus_stops: gpd.GeoDataFrame | None = None,
    bus_routes: gpd.GeoDataFrame | None = None,
) -> dict[str, int]:
    """Genera la capa de colectivos: paradas lógicas, trazados e índice.

    La capa es independiente de la grilla de isocronas: el frontend la carga
    solo cuando el usuario activa las paradas o elige una línea.

    Args:
        output_dir: Carpeta de salida (relativa a la raíz o absoluta).
        simplify_m: Simplificación de los recorridos en metros; por defecto usa
            ``config.colectivos.simplificar_recorridos_m``.
        bus_stops: Paradas lógicas opcionales (tests o datos externos); por
            defecto se cargan del cache ya agrupadas.
        bus_routes: Recorridos opcionales; por defecto se cargan del cache.

    Returns:
        Resumen con cantidad de paradas, trayectos y líneas exportadas.
    """
    config = load_config()
    output = Path(output_dir)
    if not output.is_absolute():
        output = resolve_path(str(output))
    tolerance = config.colectivos.simplificar_recorridos_m if simplify_m is None else simplify_m

    stops = bus_stops if bus_stops is not None else load_bus_stops()
    routes = bus_routes if bus_routes is not None else load_bus_routes()
    paradas = _bus_stops_payload(stops, config)
    routes_fc, index = _routes_payload(routes, config, tolerance)

    if not paradas and not routes_fc["features"]:
        logger.warning("No hay datos de colectivos en cache; no se exportó la capa.")
        return {"paradas": 0, "trayectos": 0, "lineas": 0}

    target = output / "colectivos"
    _write_json(target / "paradas.json", {"paradas": paradas})
    _write_json(target / "lineas.json", routes_fc)
    _write_json(target / "index.json", index)
    summary = {
        "paradas": len(paradas),
        "trayectos": len(routes_fc["features"]),
        "lineas": len(index["lineas"]),
    }
    logger.info("Capa de colectivos exportada: %s", summary)
    return summary


def _clean_int(value: Any) -> int | None:
    """Convierte un valor numérico opcional a entero (``None`` si falta)."""
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _clean_text(value: Any) -> str | None:
    """Devuelve el texto limpio o ``None`` si viene vacío."""
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _renabap_payload(
    barrios: gpd.GeoDataFrame | None,
    config: AppConfig,
) -> dict[str, Any]:
    """Simplifica los polígonos y arma el GeoJSON de barrios populares."""
    empty = {"type": "FeatureCollection", "features": []}
    if barrios is None or barrios.empty:
        return empty

    metric = barrios.to_crs(config.crs_metrico).copy()
    metric = metric[metric.geometry.notna() & ~metric.geometry.is_empty]
    metric["geometry"] = metric.geometry.simplify(
        RENABAP_SIMPLIFY_M, preserve_topology=True
    )
    metric = metric[
        metric.geometry.notna()
        & ~metric.geometry.is_empty
        & metric.geometry.geom_type.isin(["Polygon", "MultiPolygon"])
    ]

    geographic = metric.to_crs(config.crs_geografico)
    features: list[dict[str, Any]] = []
    for row in geographic.itertuples():
        features.append(
            {
                "type": "Feature",
                "properties": {
                    "id": _clean_int(getattr(row, "id_renabap", None)),
                    "nombre": _clean_text(getattr(row, "nombre_barrio", None))
                    or "Barrio popular",
                    "comuna": _clean_text(getattr(row, "departamento", None)),
                    "localidad": _clean_text(getattr(row, "localidad", None)),
                    "familias": _clean_int(getattr(row, "familias_aproximadas", None)),
                },
                "geometry": _round_floats(
                    mapping(row.geometry), COORD_DIGITS_RENABAP
                ),
            }
        )
    features.sort(key=lambda item: item["properties"]["nombre"].lower())
    return {"type": "FeatureCollection", "features": features}


def export_renabap_data(
    output_dir: Path | str = DEFAULT_OUTPUT_DIR,
    *,
    renabap: gpd.GeoDataFrame | None = None,
) -> dict[str, int]:
    """Genera ``renabap.json`` con los barrios populares de CABA.

    Si no hay cache, deja un warning y devuelve cero barrios para no romper el
    resto de la exportación.
    """
    config = load_config()
    output = Path(output_dir)
    if not output.is_absolute():
        output = resolve_path(str(output))
    if renabap is None:
        try:
            renabap = load_renabap()
        except (FileNotFoundError, ValueError) as exc:
            logger.warning("No se pudo cargar ReNaBaP: %s", exc)
            return {"barrios": 0}
    payload = _renabap_payload(renabap, config)
    _write_json(output / "renabap.json", payload)
    summary = {"barrios": len(payload["features"])}
    logger.info("Barrios populares exportados: %s", summary)
    return summary


def _summary_from_manifest(manifest: dict[str, Any], output: Path) -> dict[str, Any]:
    """Devuelve un resumen liviano a partir del manifiesto exportado."""
    summary = {
        "output": str(output),
        "cells": manifest["cells_total"],
        "chunks": manifest["chunks_total"],
        "pois": manifest["pois_total"],
        "minutes": manifest["minutes"],
        "cell_size_m": manifest["cell_size_m"],
    }
    renabap_file = output / "renabap.json"
    if renabap_file.exists():
        data = json.loads(renabap_file.read_text(encoding="utf-8"))
        summary["renabap"] = {"barrios": len(data.get("features", []))}
    return summary


def export_static_data(
    output_dir: Path | str = DEFAULT_OUTPUT_DIR,
    *,
    cell_size_m: float = 200.0,
    chunk_cells: int = 10,
    minutes: int = 15,
    simplify_m: float = 25.0,
    max_snap_m: float = 200.0,
    force: bool = False,
    include_bus_stops: bool = True,
    graph: Any | None = None,
    pois: gpd.GeoDataFrame | None = None,
    bus_stops: gpd.GeoDataFrame | None = None,
    bus_routes: gpd.GeoDataFrame | None = None,
    routes_simplify_m: float | None = None,
    renabap: gpd.GeoDataFrame | None = None,
) -> dict[str, Any]:
    """Genera todos los archivos estáticos de la aplicación.

    Args:
        output_dir: Carpeta de salida (relativa a la raíz del proyecto o absoluta).
        cell_size_m: Separación de la grilla en metros.
        chunk_cells: Cantidad de celdas por lado en cada archivo de chunk.
        minutes: Minutos de la isocrona a precomputar.
        simplify_m: Tolerancia de simplificación de los polígonos.
        max_snap_m: Distancia máxima al nodo de red para incluir una celda.
        force: Regenera aunque exista ``grid.json``.
        include_bus_stops: Suma las paradas de colectivo a ``transporte``
            (por defecto se incluyen; ``False`` genera un export más liviano).
        graph: Grafo de ruteo opcional (para tests).
        pois: GeoDataFrame de POIs opcional (para tests).
        bus_stops: Paradas lógicas opcionales para la capa de colectivos.
        bus_routes: Recorridos opcionales para la capa de colectivos.
        routes_simplify_m: Simplificación de los recorridos en metros.
        renabap: Barrios populares opcionales (para tests).

    Returns:
        Resumen con cantidad de celdas, chunks, POIs, colectivos y barrios.
    """
    config = load_config()
    if minutes not in config.isocronas_minutos:
        raise ValueError(
            f"minutes={minutes} no está en config.isocronas_minutos={config.isocronas_minutos}."
        )
    if cell_size_m <= 0 or chunk_cells <= 0 or simplify_m < 0:
        raise ValueError("cell_size_m y chunk_cells deben ser positivos y simplify_m >= 0.")

    output = Path(output_dir)
    if not output.is_absolute():
        output = resolve_path(str(output))

    manifest_path = output / "grid.json"
    if manifest_path.exists() and not force:
        logger.info("Los datos estáticos ya existen en %s. Usá force=True para regenerar.", output)
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        return _summary_from_manifest(manifest, output)

    if output.exists() and force:
        for subdirectory in ("chunks", "pois", "colectivos"):
            shutil.rmtree(output / subdirectory, ignore_errors=True)
        (output / "renabap.json").unlink(missing_ok=True)

    routing_graph = graph if graph is not None else load_routing_graph()
    poi_frame = (
        pois if pois is not None else load_pois(include_bus_stops=include_bus_stops)
    )

    index = _NodeIndex(routing_graph)
    cells, rows, cols = _build_cells(index, cell_size_m, max_snap_m)
    dataset = _prepare_pois(poi_frame, config)
    radius_m = walking_radius_m(minutes, config.velocidad_caminata_kmh)
    transformer = Transformer.from_crs(
        config.crs_metrico, config.crs_geografico, always_xy=True
    )

    logger.info(
        "Grilla de %sx%s celdas: %s con red peatonal cercana",
        rows,
        cols,
        len(cells),
    )

    node_cache: dict[Any, tuple[dict[str, Any], dict[str, int]]] = {}
    chunks: dict[str, list[dict[str, Any]]] = {}
    grid_cells: list[list[Any]] = []

    for position, cell in enumerate(cells):
        if cell.node not in node_cache:
            polygon = _polygon_for_node(
                routing_graph,
                cell.node,
                radius_m,
                config.isocrona_ratio_concavidad,
                simplify_m,
            )
            counts = _count_categories(dataset, polygon)
            node_cache[cell.node] = (_geometry_json(polygon, transformer), counts)
        geometry_json, counts = node_cache[cell.node]

        lon, lat = transformer.transform(cell.x, cell.y)
        lat_value = round(float(lat), COORD_DIGITS)
        lon_value = round(float(lon), COORD_DIGITS)
        chunk_id = f"{cell.row // chunk_cells}_{cell.col // chunk_cells}"

        grid_cells.append([lat_value, lon_value, chunk_id])
        chunks.setdefault(chunk_id, []).append(
            {
                "i": position,
                "lat": lat_value,
                "lon": lon_value,
                "counts": counts,
                "geometry": geometry_json,
            }
        )
        if (position + 1) % 500 == 0:
            logger.info("Procesadas %s/%s celdas", position + 1, len(cells))

    manifest = {
        "generado": datetime.now(UTC).isoformat(timespec="seconds"),
        "cell_size_m": cell_size_m,
        "chunk_cells": chunk_cells,
        "minutes": minutes,
        "speed_kmh": config.velocidad_caminata_kmh,
        "crs": config.crs_metrico,
        "rows": rows,
        "cols": cols,
        "cells_total": len(cells),
        "chunks_total": len(chunks),
        "pois_total": int(len(dataset.metric)),
        "categorias": list(config.categorias_poi),
        "cells": grid_cells,
    }

    _write_categories(config, output)
    _write_pois(dataset, config, output)
    _write_json(manifest_path, manifest)
    for chunk_id, entries in chunks.items():
        _write_json(output / "chunks" / f"iso_{chunk_id}.json", {"cells": entries})

    colectivos = export_colectivos_data(
        output,
        simplify_m=routes_simplify_m,
        bus_stops=bus_stops,
        bus_routes=bus_routes,
    )
    renabap_summary = export_renabap_data(output, renabap=renabap)
    summary = _summary_from_manifest(manifest, output)
    summary["colectivos"] = colectivos
    summary["renabap"] = renabap_summary
    logger.info("Exportación estática lista: %s", summary)
    return summary
