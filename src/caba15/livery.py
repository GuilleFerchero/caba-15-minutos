"""Colores de librea por línea de colectivo.

No existe un dataset abierto con las libreas oficiales: este mapa es una
aproximación manual cargada a partir de los colores observados en la vía
pública. Cada línea se describe con uno o dos colores; el primer tono no blanco
se usa como color principal y el otro como banda (o borde, si la línea es
blanca). Las líneas sin dato caen al color por empresa operadora.
"""

from __future__ import annotations

import unicodedata

BASE_COLORS: dict[str, str] = {
    "azul": "#1a73e8",
    "rojo": "#d62728",
    "verde": "#2e9e4b",
    "amarillo": "#f2c200",
    "blanco": "#f5f5f5",
    "marron": "#8b5a2b",
    "violeta": "#7b2fbf",
    "gris": "#9e9e9e",
    "negro": "#212121",
}

LINE_COLORS: dict[str, str] = {
    "001": "azul y amarillo",
    "002": "rojo",
    "004": "blanco",
    "005": "blanco",
    "006": "blanco y verde",
    "007": "azul",
    "008": "azul",
    "009": "blanco y azul",
    "010": "verde",
    "012": "rojo y negro",
    "015": "verde",
    "017": "verde",
    "019": "rojo",
    "020": "blanco y rojo",
    "021": "azul",
    "022": "verde",
    "023": "blanco y verde",
    "024": "verde y rojo",
    "025": "azul",
    "026": "blanco y rojo",
    "028": "verde y blanco",
    "029": "azul",
    "031": "rojo",
    "032": "rojo",
    "033": "verde",
    "034": "azul",
    "036": "rojo",
    "037": "verde",
    "039": "marrón",
    "041": "amarillo",
    "042": "blanco y rojo",
    "044": "azul",
    "045": "verde",
    "046": "azul",
    "047": "rojo",
    "049": "rojo",
    "050": "blanco",
    "051": "azul",
    "053": "azul",
    "055": "rojo",
    "056": "verde",
    "057": "blanco",
    "059": "verde",
    "060": "amarillo",
    "061": "rojo",
    "062": "rojo",
    "063": "azul",
    "064": "azul",
    "065": "blanco y verde",
    "067": "rojo",
    "068": "azul",
    "070": "verde",
    "071": "blanco y azul",
    "074": "azul",
    "075": "rojo",
    "076": "verde",
    "078": "amarillo",
    "079": "azul",
    "080": "rojo",
    "084": "azul",
    "085": "verde",
    "086": "azul",
    "087": "amarillo",
    "088": "rojo",
    "090": "amarillo",
    "091": "verde",
    "092": "verde",
    "093": "amarillo",
    "095": "verde",
    "096": "blanco y rojo",
    "097": "azul",
    "098": "amarillo",
    "099": "blanco",
    "100": "rojo",
    "101": "verde",
    "102": "rojo y azul",
    "103": "rojo",
    "105": "blanco y azul",
    "106": "blanco",
    "107": "blanco",
    "108": "blanco",
    "109": "rojo",
    "110": "rojo y azul",
    "111": "amarillo",
    "112": "azul",
    "113": "azul",
    "114": "rojo",
    "115": "rojo",
    "117": "blanco y rojo",
    "118": "azul",
    "119": "verde",
    "123": "azul y amarillo",
    "124": "rojo",
    "126": "rojo",
    "127": "amarillo",
    "128": "rojo",
    "129": "blanco",
    "130": "amarillo",
    "132": "blanco y azul",
    "133": "rojo",
    "134": "rojo",
    "135": "verde",
    "136": "blanco",
    "140": "rojo",
    "141": "rojo",
    "143": "rojo",
    "145": "violeta",
    "146": "blanco y azul",
    "148": "amarillo",
    "150": "rojo",
    "151": "azul",
    "152": "azul",
    "153": "rojo",
    "154": "verde",
    "158": "rojo",
    "159": "verde",
    "160": "rojo",
    "161": "rojo",
    "163": "blanco",
    "164": "azul",
    "165": "azul",
    "166": "rojo",
    "168": "rojo",
    "169": "azul",
    "172": "amarillo",
    "174": "azul",
    "176": "blanco",
    "177": "azul",
    "178": "rojo",
    "179": "verde",
    "180": "rojo",
    "181": "rojo",
    "182": "blanco",
    "184": "gris",
    "185": "blanco",
    "188": "rojo",
    "193": "azul",
    "194": "azul",
    "195": "blanco",
    "EBUS": "violeta",
}

WHITE_BORDER = "#3a3a3a"


def normalize_linea(linea: str | None) -> str:
    """Normaliza el número de línea a la clave de ``LINE_COLORS``.

    Las líneas numéricas se rellenan a tres dígitos (``12`` -> ``012``); el
    resto se deja en mayúsculas (``EBUS``).
    """
    text = str(linea or "").strip().upper()
    if text.isdigit():
        return f"{int(text):03d}"
    return text


def _normalize(text: str) -> str:
    """Quita acentos y pasa a minúsculas para comparar descripciones."""
    return (
        unicodedata.normalize("NFKD", text)
        .encode("ascii", "ignore")
        .decode("ascii")
        .lower()
        .strip()
    )


def _colors_for(description: str) -> list[str]:
    """Traduce una descripción (``"rojo y negro"``) a sus colores hex."""
    normalized = _normalize(description).replace(" y ", " ").replace(" con ", " ")
    return [BASE_COLORS[token] for token in normalized.split() if token in BASE_COLORS]


def line_livery(linea: str | None) -> tuple[str, str | None, str] | None:
    """Devuelve ``(color, banda, descripción)`` para una línea.

    ``banda`` es el segundo tono de la librea; en las líneas blancas es un borde
    oscuro para que se distingan del mapa. Es ``None`` en las de un solo color o
    cuando la línea no tiene librea cargada (en ese caso devuelve ``None``).
    """
    description = LINE_COLORS.get(normalize_linea(linea))
    if not description:
        return None
    colors = _colors_for(description)
    if not colors:
        return None
    white = BASE_COLORS["blanco"]
    if len(colors) == 1:
        color = colors[0]
        band = WHITE_BORDER if color == white else None
        return color, band, description

    non_white = [color for color in colors if color != white]
    color = non_white[0] if non_white else colors[0]
    band = colors[0]
    if band == color:
        band = next((candidate for candidate in colors[1:] if candidate != color), None)
    return color, band, description
