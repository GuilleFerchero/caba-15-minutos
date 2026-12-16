"""Pruebas de la exportación estática para hosting sin backend."""

from __future__ import annotations

import json
import math
from pathlib import Path

import geopandas as gpd
import networkx as nx
import pytest
from shapely.geometry import LineString, Point

from caba15.config import load_config
from caba15.static_export import (
    ROUTE_COLOR_FALLBACK,
    _NodeIndex,
    company_color,
    export_colectivos_data,
    export_static_data,
)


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


def _bus_stops() -> gpd.GeoDataFrame:
    """Paradas lógicas sintéticas: una con ida y vuelta y otra sin líneas."""
    return gpd.GeoDataFrame(
        [
            {
                "nombre": "SANTA FE 1902",
                "props": json.dumps(
                    {
                        "lineas": [
                            {"linea": "12", "sentido": "Ida"},
                            {"linea": "12", "sentido": "Vuelta"},
                            {"linea": "39", "sentido": "Ida"},
                        ]
                    }
                ),
                "geometry": Point(-58.39, -34.60),
            },
            {"nombre": "SIN DATOS", "props": None, "geometry": Point(-58.38, -34.61)},
        ],
        geometry="geometry",
        crs="EPSG:4326",
    )


def _bus_routes() -> gpd.GeoDataFrame:
    """Recorridos sintéticos con una línea numérica y EBUS."""
    return gpd.GeoDataFrame(
        [
            {
                "linea": "12",
                "recorrido": "A",
                "sentido": "Ida",
                "empresa": "TRANSPORTES CALLAO",
                "geometry": LineString([(-58.40, -34.60), (-58.39, -34.60), (-58.38, -34.60)]),
            },
            {
                "linea": "12",
                "recorrido": "A",
                "sentido": "Vuelta",
                "empresa": "TRANSPORTES CALLAO",
                "geometry": LineString([(-58.38, -34.601), (-58.40, -34.601)]),
            },
            {
                "linea": "EBUS",
                "recorrido": "LEZAMA",
                "sentido": "Ida",
                "empresa": "GCBA",
                "geometry": LineString([(-58.42, -34.59), (-58.41, -34.59)]),
            },
            {
                "linea": "999",
                "recorrido": "A",
                "sentido": "Ida",
                "empresa": "EMPRESA SIN LIBREA",
                "geometry": LineString([(-58.43, -34.60), (-58.42, -34.60)]),
            },
        ],
        geometry="geometry",
        crs="EPSG:4326",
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


def test_export_incluye_paradas_por_defecto(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Por defecto las paradas de colectivo se suman a transporte."""
    calls: list[bool] = []

    def _fake_load_pois(include_bus_stops: bool = True) -> gpd.GeoDataFrame:
        calls.append(include_bus_stops)
        return _pois()

    monkeypatch.setattr("caba15.static_export.load_pois", _fake_load_pois)

    export_static_data(
        tmp_path,
        cell_size_m=100.0,
        minutes=5,
        force=True,
        graph=_grid_graph(),
    )

    assert calls == [True]


def test_export_puede_excluir_paradas(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``include_bus_stops=False`` sigue permitiendo un export más liviano."""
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


def test_company_color_estable() -> None:
    """El color por empresa es estable y hay un fallback para datos faltantes."""
    assert company_color("Transports Callao") == company_color("TRANSPORTS CALLAO")
    assert company_color("TRANSPORTS CALLAO") != company_color("EMPRESA UNO")
    assert company_color(None) == ROUTE_COLOR_FALLBACK
    assert company_color("") == ROUTE_COLOR_FALLBACK


def test_export_colectivos_data(tmp_path: Path) -> None:
    """La capa de colectivos exporta paradas compactas, trazados e índice."""
    summary = export_colectivos_data(
        tmp_path,
        simplify_m=5.0,
        bus_stops=_bus_stops(),
        bus_routes=_bus_routes(),
    )

    assert summary == {"paradas": 1, "trayectos": 4, "lineas": 3}

    paradas = json.loads((tmp_path / "colectivos" / "paradas.json").read_text(encoding="utf-8"))
    assert paradas["paradas"] == [[-34.6, -58.39, "SANTA FE 1902", [["12", "IV"], ["39", "I"]]]]

    lineas = json.loads((tmp_path / "colectivos" / "lineas.json").read_text(encoding="utf-8"))
    assert lineas["type"] == "FeatureCollection"
    assert len(lineas["features"]) == 4
    first = lineas["features"][0]
    assert first["properties"] == {
        "linea": "12",
        "recorrido": "A",
        "sentido": "Ida",
        "empresa": "TRANSPORTES CALLAO",
        "color": "#d62728",
        "banda": "#212121",
        "librea": "rojo y negro",
    }
    assert first["properties"]["color"].startswith("#")
    assert len(first["properties"]["color"]) == 7
    assert lineas["features"][1]["properties"]["color"] == first["properties"]["color"]
    ebus = lineas["features"][2]["properties"]
    assert ebus["color"] == "#7b2fbf"
    assert ebus["banda"] is None
    assert ebus["librea"] == "violeta"
    fallback = lineas["features"][3]["properties"]
    assert fallback["color"] == company_color("EMPRESA SIN LIBREA")
    assert fallback["banda"] is None
    assert fallback["librea"] is None
    assert first["geometry"]["type"] == "LineString"
    assert all(len(point) == 2 for point in first["geometry"]["coordinates"])
    assert all(
        len(str(value).split(".")[-1]) <= 5
        for point in first["geometry"]["coordinates"]
        for value in point
    )

    index = json.loads((tmp_path / "colectivos" / "index.json").read_text(encoding="utf-8"))
    assert index["lineas"] == {"12": ["A"], "999": ["A"], "EBUS": ["LEZAMA"]}


def test_export_static_data_incluye_colectivos(tmp_path: Path) -> None:
    """La exportación completa genera también la capa de colectivos."""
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
        bus_stops=_bus_stops(),
        bus_routes=_bus_routes(),
    )

    assert summary["colectivos"] == {"paradas": 1, "trayectos": 4, "lineas": 3}
    assert (tmp_path / "colectivos" / "paradas.json").exists()
    assert (tmp_path / "colectivos" / "lineas.json").exists()
    assert (tmp_path / "colectivos" / "index.json").exists()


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
