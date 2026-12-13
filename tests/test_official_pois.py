"""Pruebas de los POIs oficiales de Buenos Aires Data."""

from __future__ import annotations

import geopandas as gpd
from shapely.geometry import Point

from caba15.config import load_config
from caba15.geo.official_pois import _name_similarity, merge_with_osm

EXPECTED_IDS = {
    "farmacias",
    "hospitales",
    "centros-salud-privados",
    "establecimientos-educativos",
    "espacios-verdes",
    "subte-estaciones",
    "comisarias-policia-ciudad",
}


def _points(rows: list[dict[str, object]]) -> gpd.GeoDataFrame:
    """Arma un GeoDataFrame de POIs en WGS84."""
    return gpd.GeoDataFrame(rows, geometry="geometry", crs="EPSG:4326")


def test_config_incluye_fuentes_oficiales_sin_gastronomia() -> None:
    """La configuración trae los siete datasets acordados y excluye gastronomía."""
    config = load_config()
    ids = {source.id for source in config.fuentes_oficiales}
    assert ids == EXPECTED_IDS
    assert "oferta-establecimientos-gastronomicos" not in ids


def test_name_similarity_normaliza_acentos_y_mayusculas() -> None:
    """La comparación ignora acentos, mayúsculas y puntuación."""
    assert _name_similarity("Hospital Garrahan", "HOSPITAL GARRAHAN") == 1.0
    assert _name_similarity("Comisaría 7-A", "Comisaria 7 A") > 0.9
    assert _name_similarity("Farmacia Central", "Panadería Luna") < 0.6


def test_merge_descarta_duplicados_y_conserva_nuevos() -> None:
    """Un oficial pegado a un OSM con nombre similar no se duplica."""
    osm = _points(
        [
            {
                "categoria": "salud",
                "nombre": "Farmacia Central",
                "props": None,
                "geometry": Point(-58.4, -34.6),
            }
        ]
    )
    official = _points(
        [
            {
                "categoria": "salud",
                "nombre": "Farmacia Central",
                "props": '{"fuente": "gcba"}',
                "geometry": Point(-58.40001, -34.60001),
            },
            {
                "categoria": "salud",
                "nombre": "Farmacia Nueva",
                "props": '{"fuente": "gcba"}',
                "geometry": Point(-58.41, -34.61),
            },
        ]
    )

    merged = merge_with_osm(osm, official)

    assert len(merged) == 2
    assert "Farmacia Nueva" in set(merged["nombre"])
    assert set(merged["fuente"]) == {"osm", "gcba"}


def test_merge_sin_oficiales_devuelve_osm() -> None:
    """Si no hay cache oficial, el merge no altera los POIs de OSM."""
    osm = _points(
        [
            {
                "categoria": "salud",
                "nombre": "Hospital",
                "props": None,
                "geometry": Point(-58.4, -34.6),
            }
        ]
    )
    empty = gpd.GeoDataFrame(
        columns=["categoria", "nombre", "props", "geometry"],
        geometry="geometry",
        crs="EPSG:4326",
    )

    assert merge_with_osm(osm, empty) is osm


def test_merge_sin_osm_conserva_oficiales() -> None:
    """Sin POIs de OSM se conservan todos los oficiales."""
    empty = gpd.GeoDataFrame(
        columns=["categoria", "nombre", "props", "geometry"],
        geometry="geometry",
        crs="EPSG:4326",
    )
    official = _points(
        [
            {
                "categoria": "salud",
                "nombre": "Farmacia Nueva",
                "props": '{"fuente": "gcba"}',
                "geometry": Point(-58.41, -34.61),
            }
        ]
    )

    merged = merge_with_osm(empty, official)

    assert len(merged) == 1
    assert merged["fuente"].iloc[0] == "gcba"
