"""Cálculo de isocronas caminables sobre la red peatonal."""

from __future__ import annotations

from typing import Any

import geopandas as gpd

from caba15.config import load_config


def compute_isochrones(
    graph: Any,
    origin_lat: float,
    origin_lon: float,
    minutes: list[int],
) -> gpd.GeoDataFrame:
    """Calcula polígonos de isocronas caminables para un punto de origen.

    Estrategia prevista:
      1. Proyectar el grafo al CRS métrico configurado.
      2. Obtener el nodo más cercano al origen.
      3. Usar ``networkx.ego_graph`` con un radio de longitud caminable
         (velocidad configurada por minuto).
      4. Construir el polígono con ``shapely.concave_hull``.

    Args:
        graph: Grafo peatonal de OSMnx.
        origin_lat: Latitud del origen en EPSG:4326.
        origin_lon: Longitud del origen en EPSG:4326.
        minutes: Minutos de isocrona a calcular.

    Returns:
        GeoDataFrame con una fila por minuto y columnas ``minutes`` y
        ``geometry``, en EPSG:4326.

    Raises:
        NotImplementedError: hasta implementar el motor geoespacial.
    """
    _ = (graph, origin_lat, origin_lon, minutes, load_config())
    raise NotImplementedError("El motor de isocronas todavía no está implementado.")
