"""Pruebas del motor geoespacial con un grafo sintético."""

from __future__ import annotations

import networkx as nx
import pytest

from caba15.config import load_config
from caba15.geo import isochrones


def _grid_graph(size: int = 3, step: float = 100.0) -> nx.MultiGraph:
    """Grilla cuadrada de ``size`` x ``size`` con aristas de longitud fija."""
    graph = nx.MultiGraph()
    for row in range(size):
        for col in range(size):
            node = row * size + col
            graph.add_node(node, x=col * step, y=row * step)
            if col:
                graph.add_edge(node, node - 1, length=step)
            if row:
                graph.add_edge(node, node - size, length=step)
    return graph


def test_walking_radius() -> None:
    """La distancia caminable se deriva de la velocidad configurada."""
    assert isochrones.walking_radius_m(5, 4.8) == pytest.approx(400.0)
    assert isochrones.walking_radius_m(15, 4.8) == pytest.approx(1200.0)


def test_compute_isochrones_grilla(monkeypatch: pytest.MonkeyPatch) -> None:
    """El motor genera un polígono válido por minuto sobre un grafo sintético."""
    graph = _grid_graph()
    monkeypatch.setattr(isochrones, "project_point", lambda lon, lat: (0.0, 0.0))
    monkeypatch.setattr(isochrones, "nearest_node_id", lambda graph, x, y: 4)

    result = isochrones.compute_isochrones(-34.6037, -58.3816, [10, 5], graph=graph)

    config = load_config()
    assert result.crs.to_string() == config.crs_metrico
    assert list(result["minutes"]) == [5, 10]
    assert all(geometry.is_valid for geometry in result.geometry)
    assert result.geometry.area.is_monotonic_increasing
