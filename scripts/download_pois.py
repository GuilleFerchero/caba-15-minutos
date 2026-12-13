"""Descarga y cachea los POIs relevantes de CABA.

Uso:
    python scripts/download_pois.py [--force]
"""

from __future__ import annotations

import argparse
import logging
import time

import geopandas as gpd
import osmnx as ox
import pandas as pd

from caba15.config import load_config, resolve_path
from caba15.utils.logging import configure_logging

logger = logging.getLogger(__name__)

RETRIES = 3
RETRY_BACKOFF_S = 5.0


def _extract_name(row: pd.Series) -> str | None:
    """Toma el primer valor no nulo de los campos de nombre habituales."""
    for field in ("name", "name:es", "official_name"):
        value = row.get(field)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _download_tag(place: str, tag: str, values: list[str]) -> gpd.GeoDataFrame:
    """Descarga los features de un tag de OSM con reintentos ante fallos de red."""
    tags = {tag: values}
    for attempt in range(1, RETRIES + 1):
        try:
            logger.info("Descargando %s=%s (intento %s)", tag, values, attempt)
            return ox.features_from_place(place, tags=tags)
        except Exception as exc:  # noqa: BLE001 - se reintenta cualquier fallo de red
            if attempt == RETRIES:
                raise
            wait = RETRY_BACKOFF_S * attempt
            logger.warning("Falló %s (%s). Reintento en %.0fs.", tag, exc, wait)
            time.sleep(wait)
    raise RuntimeError("Descarga inalcanzable")  # pragma: no cover


def main() -> None:
    """Descarga los POIs por categoría y los guarda en un GeoPackage."""
    parser = argparse.ArgumentParser(description="Descarga los POIs de CABA.")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Vuelve a descargar aunque exista el cache.",
    )
    parser.add_argument(
        "--categorias",
        nargs="+",
        help="Re-descarga solo estas categorías y las mergea con el cache existente.",
    )
    args = parser.parse_args()

    config = load_config()
    configure_logging()
    target = resolve_path(config.rutas.pois)

    # Con --force o --categorias se piden datos frescos a Overpass y no se
    # reutiliza la cache HTTP de OSMnx.
    if args.force or args.categorias:
        ox.settings.use_cache = False
        logger.info("Cache de OSMnx desactivada: se consultará Overpass.")

    if args.categorias:
        invalid = [c for c in args.categorias if c not in config.categorias_poi]
        if invalid:
            raise SystemExit(
                f"Categorías inválidas: {invalid}. Válidas: {list(config.categorias_poi)}."
            )
        selected = args.categorias
    else:
        selected = list(config.categorias_poi)

    if target.exists() and not args.force and not args.categorias:
        logger.info("Los POIs ya existen en %s. Usá --force para regenerarlos.", target)
        return

    frames: list[gpd.GeoDataFrame] = []
    for categoria in selected:
        definicion = config.categorias_poi[categoria]
        category_frames: list[gpd.GeoDataFrame] = []
        for tag, values in definicion.tags.items():
            gdf = _download_tag(config.ciudad.nombre, tag, values)
            if gdf.empty:
                logger.warning(
                    "La categoría %s no devolvió resultados para %s=%s.",
                    categoria,
                    tag,
                    values,
                )
                continue
            category_frames.append(gdf)

        if not category_frames:
            logger.warning("La categoría %s no devolvió resultados.", categoria)
            continue

        # Varias consultas pueden devolver el mismo objeto: se deduplica por osmid.
        combined = gpd.GeoDataFrame(pd.concat(category_frames, ignore_index=False))
        combined = combined[~combined.index.duplicated(keep="first")].reset_index(drop=True)
        combined["categoria"] = categoria
        combined["nombre"] = combined.apply(_extract_name, axis=1)
        frames.append(combined[["categoria", "nombre", "geometry"]].to_crs(config.crs_geografico))
        logger.info("Categoría %s: %s POIs.", categoria, len(frames[-1]))

    if not frames:
        raise SystemExit("No se descargó ningún POI; no se modificó el cache.")

    new_pois = gpd.GeoDataFrame(
        pd.concat(frames, ignore_index=True),
        crs=config.crs_geografico,
    )

    if args.categorias and target.exists():
        existing = gpd.read_file(target).to_crs(config.crs_geografico)
        existing = existing[~existing["categoria"].isin(selected)]
        pois = gpd.GeoDataFrame(
            pd.concat([existing, new_pois], ignore_index=True),
            crs=config.crs_geografico,
        )
        logger.info("Cache mergeado con las categorías %s.", selected)
    else:
        pois = new_pois

    target.parent.mkdir(parents=True, exist_ok=True)
    # Se escribe en un temporal y luego se reemplaza para no romper el cache.
    tmp = target.with_name(f"{target.stem}.tmp{target.suffix}")
    if tmp.exists():
        tmp.unlink()
    pois.to_file(tmp, layer="pois", driver="GPKG")
    tmp.replace(target)
    logger.info("POIs guardados en %s (%s filas).", target, len(pois))


if __name__ == "__main__":
    main()
