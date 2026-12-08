"""Pruebas de la exportación estática para hosting sin backend."""

from __future__ import annotations

import json
import math
from pathlib import Path

import geopandas as gpd
import networkx as nx
import pytest
from shapely.geometry import Point

from caba15.config import load_config
from caba15.static_export import _NodeIndex, export_static_data


def _grid_graph(size: int = 5, step: float = 100.0) -> nx.MultiGraph:
    """Grilla cuadrada con aristas de longitud fija en el CRS métrico."""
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


def _pois() -> gpd.GeoDataFrame:
    """POIs sintéticos en el CRS métrico."""
    config = load_config()
    return gpd.GeoDataFrame(
        [
            {"categoria": "salud", "nombre": "Hospital", "props": None},
            {"categoria": "espacios_verdes", "nombre": "Plaza", "props": None},
            {"categoria": "salud", "nombre": None, "props": None},
        ],
        geometry=[Point(200, 200), Point(100, 100), Point(300, 300)],
        crs=config.crs_metrico,
    )


def test_node_index_nearest() -> None:
    """El índice de buckets encuentra el nodo más cercano."""
    index = _NodeIndex(_grid_graph(size=3, step=100.0), bucket_m=100.0)

    node, distance = index.nearest(105.0, 95.0)

    assert node == 4
    assert distance == pytest.approx(math.hypot(5.0, 5.0))


def test_export_static_data(tmp_path: Path) -> None:
    """La exportación genera manifiesto, chunks, categorías y POIs válidos."""
    summary = export_static_data(
        tmp_path,
        cell_size_m=100.0,
        chunk_cells=2,
        minutes=5,
        simplify_m=5.0,
        max_snap_m=200.0,
        force=True,
        graph=_grid_graph(),
        pois=_pois(),
    )

    assert summary["cells"] > 0
    assert summary["chunks"] > 0
    assert summary["minutes"] == 5

    manifest = json.loads((tmp_path / "grid.json").read_text(encoding="utf-8"))
    assert manifest["minutes"] == 5
    assert manifest["cells_total"] == summary["cells"]
    assert len(manifest["cells"]) == summary["cells"]
    assert all(len(cell) == 3 for cell in manifest["cells"])

    chunk_files = list((tmp_path / "chunks").glob("*.json"))
    assert len(chunk_files) == summary["chunks"]
    chunk = json.loads(chunk_files[0].read_text(encoding="utf-8"))
    first = chunk["cells"][0]
    assert first["geometry"]["type"] == "Polygon"
    assert isinstance(first["counts"], dict)
    assert isinstance(first["i"], int)

    all_cells = [
        cell
        for path in chunk_files
        for cell in json.loads(path.read_text(encoding="utf-8"))["cells"]
    ]
    assert any(cell["counts"].get("salud") == 2 for cell in all_cells)
    assert any(cell["counts"].get("espacios_verdes") == 1 for cell in all_cells)

    salud = json.loads((tmp_path / "pois" / "salud.json").read_text(encoding="utf-8"))
    assert len(salud["features"]) == 2
    assert salud["features"][0]["geometry"]["type"] == "Point"
    assert salud["features"][0]["properties"]["nombre"] == "Hospital"

    categorias = json.loads((tmp_path / "categorias.json").read_text(encoding="utf-8"))
    assert {item["key"] for item in categorias} == set(load_config().categorias_poi)


def test_export_excluye_paradas_por_defecto(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """El flag ``include_bus_stops`` se propaga al cargar los POIs."""
    calls: list[bool] = []

    def _fake_load_pois(include_bus_stops: bool = True) -> gpd.GeoDataFrame:
        calls.append(include_bus_stops)
        return _pois()

    monkeypatch.setattr("caba15.static_export.load_pois", _fake_load_pois)

    export_static_data(
        tmp_path,
        cell_size_m=100.0,
        minutes=5,
        include_bus_stops=False,
        force=True,
        graph=_grid_graph(),
    )

    assert calls == [False]


def test_export_static_data_salta_si_existe(tmp_path: Path) -> None:
    """Sin ``force`` no se regenera un export existente."""
    first = export_static_data(
        tmp_path,
        cell_size_m=100.0,
        chunk_cells=2,
        minutes=5,
        simplify_m=5.0,
        force=True,
        graph=_grid_graph(),
        pois=_pois(),
    )
    second = export_static_data(
        tmp_path,
        cell_size_m=999.0,
        minutes=5,
        force=False,
        graph=_grid_graph(),
        pois=_pois(),
    )

    assert second["cell_size_m"] == first["cell_size_m"] == 100.0
    assert second["cells"] == first["cells"]
