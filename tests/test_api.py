"""Pruebas básicas de la API."""

from __future__ import annotations

from fastapi.testclient import TestClient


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


def test_isochrones_sin_motor(client: TestClient) -> None:
    """Mientras falte el motor, el endpoint responde 501."""
    response = client.get(
        "/api/v1/isochrones",
        params={"lat": -34.6037, "lon": -58.3816},
    )
    assert response.status_code == 501
