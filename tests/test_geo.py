"""Pruebas de humo del paquete geoespacial."""

from __future__ import annotations

import pytest

from caba15.geo import isochrones


def test_motor_no_implementado() -> None:
    """El esqueleto del motor avisa explícitamente que falta implementarse."""
    with pytest.raises(NotImplementedError):
        isochrones.compute_isochrones(None, -34.6037, -58.3816, [5])
