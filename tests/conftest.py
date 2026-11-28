"""Fixtures compartidos de pytest."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from caba15.api.main import app


@pytest.fixture()
def client() -> TestClient:
    """Cliente de pruebas para la API."""
    return TestClient(app)
