"""Pruebas de la carga de recorridos oficiales de colectivos."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from caba15.geo.bus_routes import build_bus_routes, normalize_line

KML_TEMPLATE = """<?xml version="1.0" encoding="utf-8" ?>
<kml xmlns="http://www.opengis.net/kml/2.2"><Document><Folder>
  <Placemark>
    <ExtendedData><SchemaData>
      <SimpleData name="Linea">012</SimpleData>
      <SimpleData name="Recorrido">A</SimpleData>
      <SimpleData name="Sentido">IDA</SimpleData>
      <SimpleData name="Razon_soci">TRANSPORTES CALLAO</SimpleData>
    </SchemaData></ExtendedData>
    <LineString><coordinates>-58.40,-34.60,0 -58.39,-34.60,0</coordinates></LineString>
  </Placemark>
  <Placemark>
    <ExtendedData><SchemaData>
      <SimpleData name="Linea">012</SimpleData>
      <SimpleData name="Recorrido">A</SimpleData>
      <SimpleData name="Sentido">VUELTA</SimpleData>
      <SimpleData name="Razon_soci">TRANSPORTES CALLAO</SimpleData>
    </SchemaData></ExtendedData>
    <LineString><coordinates>-58.39,-34.61,0 -58.40,-34.61,0</coordinates></LineString>
  </Placemark>
  <Placemark>
    <ExtendedData><SchemaData>
      <SimpleData name="Linea">012</SimpleData>
      <SimpleData name="Recorrido">A</SimpleData>
      <SimpleData name="Sentido">IDA</SimpleData>
      <SimpleData name="Razon_soci">TRANSPORTES CALLAO</SimpleData>
    </SchemaData></ExtendedData>
    <LineString><coordinates>-58.40,-34.60,0 -58.39,-34.60,0</coordinates></LineString>
  </Placemark>
  <Placemark>
    <ExtendedData><SchemaData>
      <SimpleData name="Linea">001</SimpleData>
      <SimpleData name="Recorrido">B</SimpleData>
      <SimpleData name="Sentido">VUELTA</SimpleData>
      <SimpleData name="Razon_soci">EMPRESA UNO</SimpleData>
    </SchemaData></ExtendedData>
    <LineString><coordinates>-58.50,-34.70,0 -58.49,-34.70,0</coordinates></LineString>
  </Placemark>
  <Placemark>
    <ExtendedData><SchemaData>
      <SimpleData name="Linea">099</SimpleData>
    </SchemaData></ExtendedData>
  </Placemark>
</Folder></Document></kml>
"""


def _write_sources(tmp_path: Path) -> tuple[Path, Path]:
    """Escribe un KML sintético y un GeoJSON de CABA con EBUS."""
    kml_path = tmp_path / "amba.kml"
    kml_path.write_text(KML_TEMPLATE, encoding="utf-8")

    caba_path = tmp_path / "caba.geojson"
    features = [
        {
            "type": "Feature",
            "properties": {
                "linea": "EBUS",
                "recorrido": "LEZAMA",
                "sentido": "IDA",
            },
            "geometry": {
                "type": "MultiLineString",
                "coordinates": [[[-58.42, -34.59], [-58.41, -34.59]]],
            },
        },
        {
            "type": "Feature",
            "properties": {"linea": "12", "recorrido": "C", "sentido": "IDA"},
            "geometry": {
                "type": "MultiLineString",
                "coordinates": [[[-58.41, -34.58], [-58.40, -34.58]]],
            },
        },
    ]
    caba_path.write_text(
        json.dumps({"type": "FeatureCollection", "features": features}),
        encoding="utf-8",
    )
    return kml_path, caba_path


def test_normalize_line() -> None:
    """Las líneas numéricas pierden ceros a la izquierda; el resto va en mayúsculas."""
    assert normalize_line("012") == "12"
    assert normalize_line(12.0) == "12"
    assert normalize_line("ebus") == "EBUS"
    assert normalize_line(None) is None


def test_build_bus_routes_combina_y_deduplica(tmp_path: Path) -> None:
    """Se prioriza AMBA, se deduplican trayectos y se suman las líneas solo-CABA."""
    kml_path, caba_path = _write_sources(tmp_path)

    routes = build_bus_routes(kml_path, caba_path)

    assert routes.crs.to_string() == "EPSG:4326"
    assert set(routes["linea"]) == {"12", "1", "EBUS"}
    assert len(routes) == 4
    assert sorted(routes["sentido"]) == ["Ida", "Ida", "Vuelta", "Vuelta"]
    assert set(routes[routes["linea"] == "EBUS"]["fuente"]) == {"caba"}
    assert set(routes[routes["linea"] == "12"]["fuente"]) == {"amba"}
    assert set(routes[routes["linea"] == "12"]["empresa"]) == {"TRANSPORTES CALLAO"}
    assert set(routes[routes["linea"] == "1"]["empresa"]) == {"EMPRESA UNO"}
    ebus = routes[routes["linea"] == "EBUS"].iloc[0]
    assert ebus["empresa"] == "GCBA"
    assert ebus.geometry.geom_type == "MultiLineString"


def test_build_bus_routes_sin_caba(tmp_path: Path) -> None:
    """El GeoJSON de CABA es opcional."""
    kml_path = tmp_path / "amba.kml"
    kml_path.write_text(KML_TEMPLATE, encoding="utf-8")

    routes = build_bus_routes(kml_path)

    assert set(routes["linea"]) == {"12", "1"}
    assert len(routes) == 3


def test_build_bus_routes_kml_vacio(tmp_path: Path) -> None:
    """Un KML sin recorridos válidos falla con un error claro."""
    kml_path = tmp_path / "vacio.kml"
    kml_path.write_text(
        '<kml xmlns="http://www.opengis.net/kml/2.2"><Document/></kml>',
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="no se encontraron recorridos"):
        build_bus_routes(kml_path)
