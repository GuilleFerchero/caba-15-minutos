"""Descarga y cachea la red peatonal de CABA con OSMnx.

Uso:
    python scripts/download_graph.py [--force]
"""

from __future__ import annotations

import argparse
import logging

import osmnx as ox

from caba15.config import load_config, resolve_path
from caba15.utils.logging import configure_logging

logger = logging.getLogger(__name__)


def main() -> None:
    """Descarga la red peatonal y la guarda como GraphML en el cache."""
    parser = argparse.ArgumentParser(description="Descarga la red peatonal de CABA.")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Vuelve a descargar aunque exista el cache.",
    )
    args = parser.parse_args()

    config = load_config()
    configure_logging()
    target = resolve_path(config.rutas.grafo)

    if target.exists() and not args.force:
        logger.info("El grafo ya existe en %s. Usá --force para regenerarlo.", target)
        return

    target.parent.mkdir(parents=True, exist_ok=True)
    bbox = config.ciudad.bbox_override
    if bbox:
        south, west, north, east = bbox
        # OSMnx 2.x espera el bbox como (izquierda, abajo, derecha, arriba).
        graph = ox.graph_from_bbox(
            bbox=(west, south, east, north),
            network_type="walk",
        )
    else:
        graph = ox.graph_from_place(config.ciudad.nombre, network_type="walk")

    ox.save_graphml(graph, filepath=target)
    logger.info(
        "Grafo guardado en %s (%s nodos, %s aristas).",
        target,
        graph.number_of_nodes(),
        graph.number_of_edges(),
    )


if __name__ == "__main__":
    main()
