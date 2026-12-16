"""Descarga y cachea los barrios populares del ReNaBaP (solo CABA).

Uso:
    python scripts/download_renabap.py [--force]
"""

from __future__ import annotations

import argparse
import json
import logging
import time
from pathlib import Path

import requests

from caba15.config import load_config, resolve_path
from caba15.geo.renabap import REQUIRED_COLUMNS, filter_caba
from caba15.utils.logging import configure_logging

logger = logging.getLogger(__name__)

# GeoJSON nacional publicado por el ReNaBaP (SISU, 2023-12-06).
RENABAP_URL = "https://www.argentina.gob.ar/sites/default/files/renabap-2023-12-06.geojson"
RETRIES = 3
RETRY_BACKOFF_S = 5.0


def _download(url: str, target: Path) -> None:
    """Descarga un archivo a disco de forma atómica y con reintentos."""
    for attempt in range(1, RETRIES + 1):
        try:
            logger.info("Descargando %s (intento %s)", url, attempt)
            response = requests.get(url, timeout=300)
            response.raise_for_status()
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp = target.with_name(f"{target.name}.tmp")
            tmp.write_bytes(response.content)
            tmp.replace(target)
            return
        except Exception as exc:  # noqa: BLE001 - se reintenta cualquier fallo de red
            if attempt == RETRIES:
                raise
            wait = RETRY_BACKOFF_S * attempt
            logger.warning("Falló la descarga (%s). Reintento en %.0fs.", exc, wait)
            time.sleep(wait)


def _validate(features: list[dict]) -> None:
    """Verifica que las features filtradas tengan las props mínimas."""
    if not features:
        raise RuntimeError("El GeoJSON del ReNaBaP no tiene barrios de CABA.")
    missing = sorted(
        {
            column
            for feature in features
            for column in REQUIRED_COLUMNS
            if column not in (feature.get("properties") or {})
        }
    )
    if missing:
        raise ValueError(f"Barrios populares sin columnas requeridas: {missing}")


def main() -> None:
    """Descarga el GeoJSON nacional y guarda solo los barrios de CABA."""
    parser = argparse.ArgumentParser(
        description="Descarga los barrios populares del ReNaBaP para CABA."
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Vuelve a descargar aunque exista el cache.",
    )
    args = parser.parse_args()

    config = load_config()
    configure_logging()
    target = resolve_path(config.rutas.renabap)
    cache_dir = resolve_path(config.rutas.cache)
    national_path = cache_dir / "renabap_nacional.geojson"

    if target.exists() and not args.force:
        logger.info("Los barrios ya existen en %s. Usá --force para regenerarlos.", target)
        return

    if args.force or not national_path.exists():
        _download(RENABAP_URL, national_path)

    payload = json.loads(national_path.read_text(encoding="utf-8-sig"))
    caba = filter_caba(payload)
    _validate(caba["features"])

    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f"{target.name}.tmp")
    tmp.write_text(
        json.dumps(caba, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    tmp.replace(target)
    logger.info(
        "Barrios populares de CABA guardados en %s (%s barrios).",
        target,
        len(caba["features"]),
    )


if __name__ == "__main__":
    main()
