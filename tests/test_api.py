"""Pruebas de la API."""

from __future__ import annotations

import json

import geopandas as gpd
import pytest
from fastapi.testclient import TestClient
from shapely.geometry import Point

from caba15.config import load_config
from caba15.geo.graph import GraphNotFoundError


def _fake_isochrones() -> gpd.GeoDataFrame:
    """Isocronas de prueba en el CRS métrico."""
    config = load_config()
    return gpd.GeoDataFrame(
        [
            {"minutes": 5, "geometry": Point(0, 0).buffer(100)},
            {"minutes": 10, "geometry": Point(0, 0).buffer(200)},
        ],
        geometry="geometry",
        crs=config.crs_metrico,
    )


def _fake_pois() -> gpd.GeoDataFrame:
    """POIs de prueba en el CRS métrico."""
    config = load_config()
    return gpd.GeoDataFrame(
        [
            {
                "categoria": "salud",
                "nombre": "Hospital de prueba",
                "geometry": Point(0, 0),
            },
            {"categoria": "educacion", "nombre": None, "geometry": Point(50, 50)},
            {
                "categoria": "transporte",
                "nombre": "1524 DEFENSA",
                "props": json.dumps({"lineas": [{"linea": "60", "sentido": "Ida"}]}),
                "geometry": Point(10, 10),
            },
        ],
        geometry="geometry",
        crs=config.crs_metrico,
    )


def test_health(client: TestClient) -> None:
    """El endpoint de salud responde ok."""
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_isochrones_rechaza_minutos_invalidos(client: TestClient) -> None:
    """Un minuto fuera de la configuración devuelve 422."""
    response = client.get(
        "/api/v1/isochrones",
        params={"lat": -34.6037, "lon": -58.3816, "minutes": "7"},
    )
    assert response.status_code == 422


def test_isochrones_ok(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """Con el motor mockeado, el endpoint devuelve el contrato completo."""
    import caba15.api.routes.isochrones as route

    monkeypatch.setattr(route, "compute_isochrones", lambda *args, **kwargs: _fake_isochrones())
    monkeypatch.setattr(route, "load_pois", _fake_pois)

    response = client.get(
        "/api/v1/isochrones",
        params={"lat": -34.6037, "lon": -58.3816},
    )

    assert response.status_code == 200
    payload = response.json()
    assert [item["minutes"] for item in payload["isochrones"]] == [5, 10]
    assert len(payload["pois"]["salud"]) == 1
    assert payload["pois"]["salud"][0]["props"]["minutos"] == 5
    assert len(payload["pois"]["transporte"]) == 1
    assert payload["pois"]["transporte"][0]["props"]["lineas"] == [
        {"linea": "60", "sentido": "Ida"}
    ]


def test_categorias(client: TestClient) -> None:
    """El endpoint devuelve las siete categorías con su metadata."""
    response = client.get("/api/v1/categorias")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 7
    keys = {item["key"] for item in data}
    assert {"salud", "educacion", "transporte", "comercios"} <= keys
    assert all(item["icono"] and item["color"] for item in data)


def test_isochrones_filtra_categorias(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Con ``categorias`` solo se devuelven las categorías pedidas."""
    import caba15.api.routes.isochrones as route

    monkeypatch.setattr(route, "compute_isochrones", lambda *args, **kwargs: _fake_isochrones())
    monkeypatch.setattr(route, "load_pois", _fake_pois)

    response = client.get(
        "/api/v1/isochrones",
        params={"lat": -34.6037, "lon": -58.3816, "categorias": "salud"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert set(payload["pois"]) == {"salud"}
    assert len(payload["pois"]["salud"]) == 1


def test_isochrones_categoria_invalida(client: TestClient) -> None:
    """Una categoría desconocida devuelve 422."""
    response = client.get(
        "/api/v1/isochrones",
        params={"lat": -34.6037, "lon": -58.3816, "categorias": "inexistente"},
    )
    assert response.status_code == 422


def test_isochrones_sin_cache(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """Si falta el cache, el endpoint responde 503 con un mensaje claro."""
    import caba15.api.routes.isochrones as route

    def _raise(*args: object, **kwargs: object) -> None:
        raise GraphNotFoundError("Falta el grafo")

    monkeypatch.setattr(route, "compute_isochrones", _raise)

    response = client.get(
        "/api/v1/isochrones",
        params={"lat": -34.6037, "lon": -58.3816},
    )
    assert response.status_code == 503
