"""Descarga y cachea los recorridos oficiales de colectivos de AMBA y CABA.

Uso:
    python scripts/download_bus_routes.py [--force]
"""

from __future__ import annotations

import argparse
import logging
import time
from pathlib import Path

import requests

from caba15.config import load_config, resolve_path
from caba15.geo.bus_routes import build_bus_routes
from caba15.utils.logging import configure_logging

logger = logging.getLogger(__name__)

# KML de recorridos AMBA (Secretaría de Transporte, CC-BY-4.0).
AMBA_KML_URL = (
    "https://datos.transporte.gob.ar/dataset/"
    "d67bd5a0-bd6e-4b02-a7ba-a9dd329b0d5e/resource/"
    "434c8107-b3ae-46cc-919e-a98b603c1ced/download/lineas_jn_rmba_cnrt.kml"
)
# GeoJSON de recorridos de Buenos Aires Data (CC-BY-2.5-AR); aporta líneas
# que no están en el KML, como EBUS.
CABA_GEOJSON_URL = (
    "https://cdn.buenosaires.gob.ar/datosabiertos/datasets/"
    "transporte-y-obras-publicas/colectivos-recorridos/recorrido-colectivos.geojson"
)
RETRIES = 3
RETRY_BACKOFF_S = 5.0
REQUEST_PAUSE_S = 1.0


def _download(url: str, target: Path) -> None:
    """Descarga un archivo a disco de forma atómica y con reintentos."""
    for attempt in range(1, RETRIES + 1):
        try:
            logger.info("Descargando %s (intento %s)", url, attempt)
            response = requests.get(url, timeout=180)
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


def main() -> None:
    """Descarga los recorridos y genera el GeoPackage combinado."""
    parser = argparse.ArgumentParser(
        description="Descarga los recorridos de colectivos oficiales de AMBA y CABA."
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Vuelve a descargar aunque exista el cache.",
    )
    args = parser.parse_args()

    config = load_config()
    configure_logging()
    target = resolve_path(config.rutas.bus_routes)
    cache_dir = resolve_path(config.rutas.cache)
    amba_path = cache_dir / "recorridos_amba.kml"
    caba_path = cache_dir / "colectivos_recorridos_caba.geojson"

    if target.exists() and not args.force:
        logger.info("Los recorridos ya existen en %s. Usá --force para regenerarlos.", target)
        return

    cache_dir.mkdir(parents=True, exist_ok=True)
    if args.force or not amba_path.exists():
        _download(AMBA_KML_URL, amba_path)
        time.sleep(REQUEST_PAUSE_S)
    if args.force or not caba_path.exists():
        _download(CABA_GEOJSON_URL, caba_path)

    routes = build_bus_routes(amba_path, caba_path)
    tmp = target.with_name(f"{target.stem}.tmp{target.suffix}")
    if tmp.exists():
        tmp.unlink()
    routes.to_file(tmp, layer="bus_routes", driver="GPKG")
    tmp.replace(target)
    logger.info(
        "Recorridos guardados en %s (%s trayectos, %s líneas).",
        target,
        len(routes),
        routes["linea"].nunique(),
    )


if __name__ == "__main__":
    main()
