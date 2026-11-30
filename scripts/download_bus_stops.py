"""Descarga y cachea las paradas de colectivo oficiales de CABA.

Uso:
    python scripts/download_bus_stops.py [--force]
"""

from __future__ import annotations

import argparse
import logging
import time
from pathlib import Path

import pandas as pd

from caba15.config import load_config, resolve_path
from caba15.geo.bus_stops import build_bus_stops
from caba15.utils.logging import configure_logging

logger = logging.getLogger(__name__)

CSV_URL = (
    "https://cdn.buenosaires.gob.ar/datosabiertos/datasets/"
    "transporte-y-obras-publicas/colectivos-paradas/paradas-de-colectivo.csv"
)
RETRIES = 3
RETRY_BACKOFF_S = 5.0


def _download(url: str, target: Path) -> None:
    """Descarga el CSV a ``target`` con reintentos ante fallos de red."""
    for attempt in range(1, RETRIES + 1):
        try:
            logger.info("Descargando paradas de colectivo (intento %s)", attempt)
            df = pd.read_csv(url, encoding="utf-8-sig")
            df.to_csv(target, index=False, encoding="utf-8")
            return
        except Exception as exc:  # noqa: BLE001 - se reintenta cualquier fallo de red
            if attempt == RETRIES:
                raise
            wait = RETRY_BACKOFF_S * attempt
            logger.warning("Falló la descarga (%s). Reintento en %.0fs.", exc, wait)
            time.sleep(wait)


def main() -> None:
    """Descarga el CSV y genera el GeoPackage de paradas de colectivo."""
    parser = argparse.ArgumentParser(description="Descarga las paradas de colectivo de CABA.")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Vuelve a descargar aunque exista el cache.",
    )
    args = parser.parse_args()

    config = load_config()
    configure_logging()
    target = resolve_path(config.rutas.bus_stops)
    csv_path = resolve_path(config.rutas.cache) / "colectivos_paradas.csv"

    if target.exists() and not args.force:
        logger.info("Las paradas ya existen en %s. Usá --force para regenerarlas.", target)
        return

    csv_path.parent.mkdir(parents=True, exist_ok=True)
    if args.force or not csv_path.exists():
        _download(CSV_URL, csv_path)

    gdf = build_bus_stops(csv_path)
    tmp = target.with_name(f"{target.stem}.tmp{target.suffix}")
    if tmp.exists():
        tmp.unlink()
    gdf.to_file(tmp, layer="bus_stops", driver="GPKG")
    tmp.replace(target)
    logger.info("Paradas guardadas en %s (%s filas).", target, len(gdf))


if __name__ == "__main__":
    main()
