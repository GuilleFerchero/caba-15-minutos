"""Pruebas del mapa manual de libreas por línea de colectivo."""

from __future__ import annotations

from caba15.livery import BASE_COLORS, LINE_COLORS, line_livery, normalize_linea


def test_normalize_linea() -> None:
    """Las líneas numéricas se rellenan a tres dígitos y el resto va en mayúsculas."""
    assert normalize_linea("12") == "012"
    assert normalize_linea(" 012 ") == "012"
    assert normalize_linea("195") == "195"
    assert normalize_linea("ebus") == "EBUS"
    assert normalize_linea(None) == ""


def test_line_livery_tonos_conocidos() -> None:
    """Los colores simples, dobles y blancos resuelven como se espera."""
    assert line_livery("12") == ("#d62728", "#212121", "rojo y negro")
    assert line_livery("1") == ("#1a73e8", "#f2c200", "azul y amarillo")
    assert line_livery("99") == ("#f5f5f5", "#3a3a3a", "blanco")
    assert line_livery("5") == ("#f5f5f5", "#3a3a3a", "blanco")
    assert line_livery("36") == ("#d62728", None, "rojo")
    assert line_livery("112") == ("#1a73e8", None, "azul")
    assert line_livery("165") == ("#1a73e8", None, "azul")
    assert line_livery("EBUS") == ("#7b2fbf", None, "violeta")
    assert line_livery("39") == ("#8b5a2b", None, "marrón")


def test_line_livery_sin_dato() -> None:
    """Cualquier línea desconocida cae al fallback de empresa."""
    assert line_livery("141") == ("#d62728", None, "rojo")
    assert line_livery("9999") is None
    assert line_livery("") is None


def test_mapa_de_libreas_consistente() -> None:
    """Cada descripción del mapa resuelve a colores válidos."""
    assert all(color.startswith("#") and len(color) == 7 for color in BASE_COLORS.values())
    assert all(
        key == "EBUS" or (key.isdigit() and len(key) == 3) for key in LINE_COLORS
    )
    assert all(line_livery(key) is not None for key in LINE_COLORS)
