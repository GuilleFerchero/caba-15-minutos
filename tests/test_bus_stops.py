"""Pruebas de la construcción de paradas de colectivo."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from caba15.geo.bus_stops import build_bus_stops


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
