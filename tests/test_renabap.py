"""Pruebas de la capa de barrios populares del ReNaBaP."""

from __future__ import annotations

import json
from pathlib import Path

import geopandas as gpd
import networkx as nx
import pytest
from shapely.geometry import Point, Polygon

from caba15.config import load_config
from caba15.geo.renabap import (
    CABA_PROVINCE,
    filter_caba,
    is_caba_province,
    load_renabap,
)
from caba15.static_export import _renabap_payload, export_renabap_data, export_static_data


def _grid_graph(size: int = 5, step: float = 100.0) -> nx.MultiGraph:
    """Grilla cuadrada mínima para la exportación completa."""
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
        [{"categoria": "salud", "nombre": "Hospital", "props": None}],
        geometry=[Point(200, 200)],
        crs=config.crs_metrico,
    )


def _renabap() -> gpd.GeoDataFrame:
    """Dos barrios sintéticos con nombres desordenados a propósito."""
    return gpd.GeoDataFrame(
        [
            {
                "id_renabap": 31,
                "nombre_barrio": "Villa 31",
                "provincia": CABA_PROVINCE,
                "departamento": "Comuna 1",
                "localidad": "Retiro",
                "familias_aproximadas": 1500.0,
                "geometry": Polygon(
                    [
                        (-58.3812345, -34.5912345),
                        (-58.3712345, -34.5912345),
                        (-58.3712345, -34.5812345),
                        (-58.3812345, -34.5912345),
                    ]
                ),
            },
            {
                "id_renabap": 99,
                "nombre_barrio": "Barrio Azul",
                "provincia": CABA_PROVINCE,
                "departamento": "Comuna 8",
                "localidad": "Villa Lugano",
                "familias_aproximadas": 250,
                "geometry": Polygon(
                    [
                        (-58.3912345, -34.6012345),
                        (-58.3812345, -34.6012345),
                        (-58.3812345, -34.5912345),
                        (-58.3912345, -34.6012345),
                    ]
                ),
            },
        ],
        geometry="geometry",
        crs="EPSG:4326",
    )


def test_filter_caba_ignora_otras_provincias() -> None:
    """El filtro tolera acentos y descarta la provincia de Buenos Aires."""
    payload = {
        "type": "FeatureCollection",
        "features": [
            {"properties": {"provincia": CABA_PROVINCE}},
            {"properties": {"provincia": "CIUDAD AUTONOMA DE BUENOS AIRES"}},
            {"properties": {"provincia": "Buenos Aires"}},
            {"properties": {}},
        ],
    }

    caba = filter_caba(payload)

    assert len(caba["features"]) == 2
    assert is_caba_province("Ciudad de Buenos Aires")
    assert not is_caba_province("Provincia de Buenos Aires")


def test_renabap_payload_compacta_y_ordena() -> None:
    """El payload simplifica geometrías, ordena y conserva props útiles."""
    payload = _renabap_payload(_renabap(), load_config())

    assert [item["properties"]["nombre"] for item in payload["features"]] == [
        "Barrio Azul",
        "Villa 31",
    ]
    first = payload["features"][0]["properties"]
    assert first == {
        "id": 99,
        "nombre": "Barrio Azul",
        "comuna": "Comuna 8",
        "localidad": "Villa Lugano",
        "familias": 250,
    }
    coordinates = payload["features"][1]["geometry"]["coordinates"][0]
    assert all(
        len(str(value).split(".")[-1]) <= 5 for point in coordinates for value in point
    )


def test_export_renabap_data(tmp_path: Path) -> None:
    """La exportación escribe ``renabap.json`` y devuelve el conteo."""
    summary = export_renabap_data(tmp_path, renabap=_renabap())

    assert summary == {"barrios": 2}
    data = json.loads((tmp_path / "renabap.json").read_text(encoding="utf-8"))
    assert data["type"] == "FeatureCollection"
    assert len(data["features"]) == 2


def test_export_renabap_sin_cache_devuelve_cero(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Si falta el cache, la capa se omite sin romper la exportación."""

    def _missing() -> Path:
        return tmp_path / "no-existe.geojson"

    monkeypatch.setattr("caba15.geo.renabap.renabap_path", _missing)

    assert export_renabap_data(tmp_path) == {"barrios": 0}


def test_load_renabap_sin_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """El loader explica cómo generar el cache faltante."""

    def _missing() -> Path:
        return tmp_path / "no-existe.geojson"

    monkeypatch.setattr("caba15.geo.renabap.renabap_path", _missing)

    with pytest.raises(FileNotFoundError, match="download_renabap"):
        load_renabap()


def test_export_static_data_incluye_renabap(tmp_path: Path) -> None:
    """La exportación completa integra la capa de barrios populares."""
    summary = export_static_data(
        tmp_path,
        cell_size_m=100.0,
        minutes=5,
        force=True,
        graph=_grid_graph(),
        pois=_pois(),
        renabap=_renabap(),
    )

    assert summary["renabap"] == {"barrios": 2}
    assert (tmp_path / "renabap.json").exists()
