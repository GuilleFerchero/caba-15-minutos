"""Carga y cache de la red peatonal de CABA con OSMnx."""

from __future__ import annotations

import logging
import threading
from functools import lru_cache
from pathlib import Path
from typing import Any

from caba15.config import load_config, resolve_path

logger = logging.getLogger(__name__)
_projected_lock = threading.Lock()


class GraphNotFoundError(FileNotFoundError):
    """Se lanza cuando el grafo peatonal no está cacheado."""


def graph_path() -> Path:
    """Devuelve la ruta absoluta del grafo peatonal cacheado."""
    return resolve_path(load_config().rutas.grafo)


def _load_raw_graph() -> Any:
    """Lee el GraphML desde el cache sin reproyectar."""
    import osmnx as ox

    path = graph_path()
    if not path.exists():
        raise GraphNotFoundError(
            f"No existe el grafo peatonal en {path}. "
            "Ejecutá 'python scripts/download_graph.py' primero."
        )
    logger.info("Cargando grafo peatonal desde %s", path)
    return ox.load_graphml(path)


@lru_cache(maxsize=1)
def load_walk_graph() -> Any:
    """Carga el grafo peatonal en EPSG:4326 (cacheado)."""
    return _load_raw_graph()


@lru_cache(maxsize=1)
def load_projected_graph() -> Any:
    """Carga el grafo peatonal reproyectado al CRS métrico (cacheado).

    Se usa un lock para que dos requests concurrentes no carguen el grafo a la
    vez en el primer acceso.
    """
    import osmnx as ox

    with _projected_lock:
        graph = _load_raw_graph()
        metric_crs = load_config().crs_metrico
        projected = ox.project_graph(graph, to_crs=metric_crs)
    logger.info("Grafo reproyectado a %s", metric_crs)
    return projected


@lru_cache(maxsize=1)
def load_routing_graph() -> Any:
    """Grafo métrico no dirigido para calcular isocronas (cacheado)."""
    projected = load_projected_graph()
    routing = projected.to_undirected()
    logger.info("Grafo de ruteo no dirigido listo")
    return routing


def nearest_node_id(graph: Any, x: float, y: float) -> int:
    """Devuelve el id del nodo más cercano a un punto (x, y) del grafo.

    Se resuelve con NumPy para no depender de ``scipy`` (dependencia opcional
    de OSMnx): sobre ~50k nodos la búsqueda lineal es despreciable.
    """
    import numpy as np

    nodes = list(graph.nodes)
    xs = np.fromiter((graph.nodes[node]["x"] for node in nodes), dtype=float)
    ys = np.fromiter((graph.nodes[node]["y"] for node in nodes), dtype=float)
    distances = (xs - x) ** 2 + (ys - y) ** 2
    return int(nodes[int(np.argmin(distances))])
