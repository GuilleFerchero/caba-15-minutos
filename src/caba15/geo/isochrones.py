"""Cálculo de isocronas caminables sobre la red peatonal."""

from __future__ import annotations

import logging
from typing import Any

import geopandas as gpd
import networkx as nx
import shapely
from shapely.geometry import MultiPoint, Point, Polygon

from caba15.config import load_config
from caba15.geo.graph import load_routing_graph, nearest_node_id
from caba15.geo.projection import project_point

logger = logging.getLogger(__name__)


def walking_radius_m(minutes: int, speed_kmh: float) -> float:
    """Convierte minutos a distancia caminable en metros."""
    return speed_kmh * 1000 / 60 * minutes


def _polygon_from_nodes(
    graph: Any,
    nodes: list[int],
    fallback: Point,
    ratio: float,
) -> Polygon:
    """Construye el polígono de la isocrona con concave hull.

    Si el hull no es un polígono válido, cae al convex hull; con muy pocos
    nodos, usa un buffer pequeño alrededor del origen.
    """
    if len(nodes) < 3:
        return fallback.buffer(50.0)
    points = MultiPoint([(graph.nodes[node]["x"], graph.nodes[node]["y"]) for node in nodes])
    hull = shapely.concave_hull(points, ratio=ratio)
    if hull.is_empty or hull.geom_type != "Polygon":
        hull = points.convex_hull
    return hull


def compute_isochrones(
    origin_lat: float,
    origin_lon: float,
    minutes: list[int],
    graph: Any | None = None,
) -> gpd.GeoDataFrame:
    """Calcula polígonos de isocronas caminables para un punto de origen.

    Estrategia:
      1. Proyectar el origen al CRS métrico.
      2. Obtener el nodo del grafo más cercano al origen.
      3. Calcular una sola Dijkstra con corte en el radio máximo y derivar los
         nodos alcanzables para cada minuto.
      4. Construir el polígono con ``shapely.concave_hull``.

    Args:
        origin_lat: Latitud del origen en EPSG:4326.
        origin_lon: Longitud del origen en EPSG:4326.
        minutes: Minutos de isocrona a calcular.
        graph: Grafo no dirigido ya reproyectado al CRS métrico (opcional; por
            defecto se carga desde el cache).

    Returns:
        GeoDataFrame en el CRS métrico con columnas ``minutes`` y ``geometry``.
    """
    if not minutes:
        raise ValueError("Se requiere al menos un minuto de isocrona.")

    config = load_config()
    projected = graph if graph is not None else load_routing_graph()

    x, y = project_point(origin_lon, origin_lat)
    node = nearest_node_id(projected, x, y)
    fallback = Point(projected.nodes[node]["x"], projected.nodes[node]["y"])

    max_radius = walking_radius_m(max(minutes), config.velocidad_caminata_kmh)
    distances = nx.single_source_dijkstra_path_length(
        projected,
        node,
        cutoff=max_radius,
        weight="length",
    )

    rows: list[dict[str, Any]] = []
    for minute in sorted(minutes):
        radius = walking_radius_m(minute, config.velocidad_caminata_kmh)
        nodes = [candidate for candidate, distance in distances.items() if distance <= radius]
        logger.debug("Isocrona de %s min: %s nodos alcanzables", minute, len(nodes))
        polygon = _polygon_from_nodes(
            projected,
            nodes,
            fallback,
            config.isocrona_ratio_concavidad,
        )
        rows.append({"minutes": minute, "geometry": polygon})

    return gpd.GeoDataFrame(rows, geometry="geometry", crs=config.crs_metrico)
