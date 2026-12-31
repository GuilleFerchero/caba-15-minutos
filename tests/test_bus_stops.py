"""Pruebas de la construcción de paradas de colectivo."""

from __future__ import annotations

import json
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import Point

from caba15.geo.bus_stops import build_bus_stops, merge_bus_stops
from caba15.geo.pois import _mark_bus_stop


def test_mark_bus_stop() -> None:
    """Las props de una parada llevan la marca que evita duplicar el marcador."""
    props = json.loads(_mark_bus_stop('{"lineas": [{"linea": "12", "sentido": "Ida"}]}'))
    assert props["parada_colectivo"] is True
    assert props["lineas"][0]["linea"] == "12"
    assert json.loads(_mark_bus_stop(None)) == {"parada_colectivo": True}


def _write_csv(tmp_path: Path) -> Path:
    """Escribe un CSV sintético con el esquema de BA Data."""
    rows = [
        {
            "CALLE": "DEFENSA",
            "ALT PLANO": "1524",
            "DIRECCION": "1524 DEFENSA",
            "coord_X": -58.371,
            "coord_Y": -34.625,
            "COMUNA": 1,
            "BARRIO": "SAN TELMO",
            "L1": "22",
            "l1_sen": "V",
            "L2": "53",
            "l2_sen": "I",
            "L3": None,
            "l3_sen": None,
            "L4": None,
            "l4_sen": None,
            "L5": None,
            "l5_sen": None,
            "L6": None,
            "l6_sen": None,
        },
        {
            "CALLE": "MITRE",
            "ALT PLANO": "906",
            "DIRECCION": "906 MITRE",
            "coord_X": -58.379,
            "coord_Y": -34.607,
            "COMUNA": 1,
            "BARRIO": "SAN NICOLAS",
            "L1": "105",
            "l1_sen": "v",
            "L2": None,
            "l2_sen": None,
            "L3": None,
            "l3_sen": None,
            "L4": None,
            "l4_sen": None,
            "L5": None,
            "l5_sen": None,
            "L6": None,
            "l6_sen": None,
        },
    ]
    path = tmp_path / "paradas.csv"
    pd.DataFrame(rows).to_csv(path, index=False)
    return path


def test_build_bus_stops(tmp_path: Path) -> None:
    """Se parsean líneas, sentidos y coordenadas."""
    gdf = build_bus_stops(_write_csv(tmp_path))

    assert len(gdf) == 2
    assert gdf.crs.to_string() == "EPSG:4326"

    first = json.loads(gdf.iloc[0]["props"])
    assert {"linea": "22", "sentido": "Vuelta"} in first["lineas"]
    assert {"linea": "53", "sentido": "Ida"} in first["lineas"]
    assert gdf.iloc[0].geometry.x == -58.371
    assert gdf.iloc[0].geometry.y == -34.625

    second = json.loads(gdf.iloc[1]["props"])
    assert second["lineas"] == [{"linea": "105", "sentido": "Vuelta"}]


def test_build_bus_stops_filtra_bbox(tmp_path: Path) -> None:
    """El bbox descarta las paradas fuera del área pedida."""
    gdf = build_bus_stops(_write_csv(tmp_path), bbox=[-34.62, -58.38, -34.60, -58.37])

    assert len(gdf) == 1
    assert gdf.iloc[0]["nombre"] == "906 MITRE"


def test_build_bus_stops_columnas_mayusculas(tmp_path: Path) -> None:
    """El CSV oficial usa ``Coord_X``/``Coord_Y``; se aceptan ambos formatos."""
    path = _write_csv(tmp_path)
    frame = pd.read_csv(path)
    frame = frame.rename(columns={"coord_X": "Coord_X", "coord_Y": "Coord_Y"})
    frame.to_csv(path, index=False)

    gdf = build_bus_stops(path)

    assert len(gdf) == 2
    assert gdf.iloc[0].geometry.x == -58.371
    assert gdf.iloc[0].geometry.y == -34.625


def _stops_for_merge() -> gpd.GeoDataFrame:
    """Postes sintéticos: dos de la línea 12 a ~30 m, otro a ~30 m y uno a ~150 m."""
    lon, lat = -58.39, -34.60
    rows = [
        {
            "nombre": "SANTA FE 1902",
            "props": json.dumps({"lineas": [{"linea": "12", "sentido": "Ida"}]}),
            "geometry": Point(lon, lat),
        },
        {
            "nombre": "SANTA FE 1904",
            "props": json.dumps({"lineas": [{"linea": "12", "sentido": "Vuelta"}]}),
            "geometry": Point(lon + 0.00033, lat),
        },
        {
            "nombre": "OTRA LINEA",
            "props": json.dumps({"lineas": [{"linea": "5", "sentido": "Ida"}]}),
            "geometry": Point(lon, lat + 0.00027),
        },
        {
            "nombre": "SANTA FE 2050",
            "props": json.dumps({"lineas": [{"linea": "12", "sentido": "Ida"}]}),
            "geometry": Point(lon + 0.00164, lat),
        },
    ]
    return gpd.GeoDataFrame(rows, geometry="geometry", crs="EPSG:4326")


def test_merge_bus_stops_une_ida_y_vuelta() -> None:
    """Dos postes cercanos de la misma línea quedan en una sola parada lógica."""
    merged = merge_bus_stops(_stops_for_merge(), threshold_m=60.0)

    assert len(merged) == 3
    props = [json.loads(value)["lineas"] for value in merged["props"]]
    assert [{"linea": "12", "sentido": "Ida"}, {"linea": "12", "sentido": "Vuelta"}] in props
    assert [{"linea": "5", "sentido": "Ida"}] in props
    assert [{"linea": "12", "sentido": "Ida"}] in props

    combined = merged.iloc[0]
    assert combined["nombre"] in {"SANTA FE 1902", "SANTA FE 1904"}
    lon, lat = combined.geometry.x, combined.geometry.y
    assert lon == pytest.approx(-58.39 + 0.00033 / 2, abs=1e-4)
    assert lat == pytest.approx(-34.60, abs=1e-4)


def test_merge_bus_stops_respeta_umbral() -> None:
    """Con un umbral menor a la separación no se fusionan los postes."""
    merged = merge_bus_stops(_stops_for_merge(), threshold_m=20.0)

    assert len(merged) == 4


def test_merge_bus_stops_vacio() -> None:
    """Un GeoDataFrame vacío se devuelve sin cambios."""
    empty = gpd.GeoDataFrame(
        columns=["nombre", "props", "geometry"], geometry="geometry", crs="EPSG:4326"
    )

    merged = merge_bus_stops(empty)

    assert merged.empty
