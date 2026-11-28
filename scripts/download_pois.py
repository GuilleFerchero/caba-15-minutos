"""Descarga y cachea los POIs relevantes de CABA.

Uso:
    python scripts/download_pois.py [--force]
"""

from __future__ import annotations

import argparse
import logging

import geopandas as gpd
import osmnx as ox
import pandas as pd

from caba15.config import load_config, resolve_path
from caba15.utils.logging import configure_logging

logger = logging.getLogger(__name__)


def _extract_name(row: pd.Series) -> str | None:
    """Toma el primer valor no nulo de los campos de nombre habituales."""
    for field in ("name", "name:es", "official_name"):
        value = row.get(field)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def main() -> None:
    """Descarga los POIs por categoría y los guarda en un GeoPackage."""
    parser = argparse.ArgumentParser(description="Descarga los POIs de CABA.")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Vuelve a descargar aunque exista el cache.",
    )
    args = parser.parse_args()

    config = load_config()
    configure_logging()
    target = resolve_path(config.rutas.pois)

    if target.exists() and not args.force:
        logger.info("Los POIs ya existen en %s. Usá --force para regenerarlos.", target)
        return

    frames: list[gpd.GeoDataFrame] = []
    for categoria, definicion in config.categorias_poi.items():
        tags = {definicion.tag: definicion.valores}
        logger.info("Descargando categoría %s con tags %s", categoria, tags)
        gdf = ox.features_from_place(config.ciudad.nombre, tags=tags)
        if gdf.empty:
            logger.warning("La categoría %s no devolvió resultados.", categoria)
            continue
        gdf = gdf.reset_index(drop=True)
        gdf["categoria"] = categoria
        gdf["nombre"] = gdf.apply(_extract_name, axis=1)
        frames.append(
            gdf[["categoria", "nombre", "geometry"]].to_crs(config.crs_geografico)
        )

    if not frames:
        raise SystemExit("No se descargó ningún POI.")

    target.parent.mkdir(parents=True, exist_ok=True)
    pois = gpd.GeoDataFrame(
        pd.concat(frames, ignore_index=True),
        crs=config.crs_geografico,
    )
    pois.to_file(target, layer="pois", driver="GPKG")
    logger.info("POIs guardados en %s (%s filas).", target, len(pois))


if __name__ == "__main__":
    main()
