"""Carga y cache de la red peatonal de CABA con OSMnx."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from caba15.config import load_config, resolve_path

logger = logging.getLogger(__name__)


class GraphNotFoundError(FileNotFoundError):
    """Se lanza cuando el grafo peatonal no está cacheado."""


def graph_path() -> Path:
    """Devuelve la ruta absoluta del grafo peatonal cacheado."""
    return resolve_path(load_config().rutas.grafo)


def load_walk_graph() -> Any:
    """Carga el grafo peatonal desde el cache local.

    La descarga se hace con ``scripts/download_graph.py`` para no bloquear los
    requests de la API. OSMnx se importa de forma diferida porque es pesado.
    """
    import osmnx as ox

    path = graph_path()
    if not path.exists():
        raise GraphNotFoundError(
            f"No existe el grafo peatonal en {path}. "
            "Ejecutá 'python scripts/download_graph.py' primero."
        )
    logger.info("Cargando grafo peatonal desde %s", path)
    return ox.load_graphml(path)
