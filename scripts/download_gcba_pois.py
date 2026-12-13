"""Descarga y normaliza los POIs oficiales de Buenos Aires Data.

Uso:
    python scripts/download_gcba_pois.py [--force] [--datasets farmacias ...]
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import time
import unicodedata
from pathlib import Path
from typing import Any

import geopandas as gpd
import pandas as pd
import requests

from caba15.config import OfficialPoiSource, load_config, resolve_path
from caba15.utils.logging import configure_logging

logger = logging.getLogger(__name__)

CKAN_URL = "https://data.buenosaires.gob.ar/api/3/action/package_show"
RETRIES = 3
RETRY_BACKOFF_S = 5.0
REQUEST_PAUSE_S = 1.0
NAME_FALLBACKS = ("nombre", "objeto", "estacion", "name")
PROPS_FIELDS = (
    "barrio",
    "comuna",
    "tipo",
    "gestion",
    "nivel_moda",
    "clasificac",
    "linea",
    "direccion",
    "dirreccion",
    "telefono",
    "telefonos",
)
PREFERENCE = {"geojson": 0, "json": 1, "csv": 2}


def _norm(value: Any) -> str:
    """Normaliza texto para comparar nombres de recursos."""
    text = "" if value is None else str(value)
    text = unicodedata.normalize("NFKD", text)
    text = text.encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def _get(url: str, **kwargs: Any) -> requests.Response:
    """Hace un GET con reintentos ante fallos de red."""
    for attempt in range(1, RETRIES + 1):
        try:
            logger.info("GET %s (intento %s)", url, attempt)
            response = requests.get(url, **kwargs)
            response.raise_for_status()
            return response
        except Exception as exc:  # noqa: BLE001 - se reintenta cualquier fallo de red
            if attempt == RETRIES:
                raise
            wait = RETRY_BACKOFF_S * attempt
            logger.warning("Falló %s (%s). Reintento en %.0fs.", url, exc, wait)
            time.sleep(wait)
    raise RuntimeError("Descarga inalcanzable")  # pragma: no cover


def _select_resource(source: OfficialPoiSource) -> dict[str, Any]:
    """Elige el recurso descargable del paquete CKAN según formato y filtro."""
    response = _get(CKAN_URL, params={"id": source.id}, timeout=60)
    resources = response.json()["result"].get("resources", [])
    candidates = [
        resource
        for resource in resources
        if str(resource.get("format", "")).lower() in PREFERENCE
    ]
    if not candidates:
        raise RuntimeError(f"{source.id}: sin recurso GeoJSON/JSON/CSV utilizable")
    if source.filtro:
        wanted = _norm(source.filtro)
        filtered = [
            resource
            for resource in candidates
            if wanted in _norm(resource.get("name", ""))
        ]
        if filtered:
            candidates = filtered
    candidates.sort(
        key=lambda item: PREFERENCE.get(str(item.get("format", "")).lower(), 9)
    )
    return candidates[0]


def _download_file(url: str, target: Path) -> None:
    """Descarga un recurso a disco de forma atómica."""
    response = _get(url, timeout=180)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f"{target.name}.tmp")
    tmp.write_bytes(response.content)
    tmp.replace(target)


def _to_float(series: pd.Series) -> pd.Series:
    """Convierte una columna numérica que puede usar coma decimal."""
    return pd.to_numeric(
        series.astype(str).str.replace(",", ".", regex=False),
        errors="coerce",
    )


def _load_csv(path: Path) -> gpd.GeoDataFrame:
    """Carga un CSV con coordenadas y lo convierte en GeoDataFrame WGS84."""
    try:
        frame = pd.read_csv(path, sep=None, engine="python", encoding="utf-8-sig")
    except UnicodeDecodeError:
        frame = pd.read_csv(path, sep=None, engine="python", encoding="latin-1")

    columns = {_norm(column): column for column in frame.columns}
    lon_col = next(
        (columns[key] for key in ("long", "lon", "longitud", "x") if key in columns),
        None,
    )
    lat_col = next(
        (columns[key] for key in ("lat", "latitud", "y") if key in columns),
        None,
    )
    if lon_col is None or lat_col is None:
        raise RuntimeError(f"{path.name}: sin columnas de longitud/latitud")

    frame[lon_col] = _to_float(frame[lon_col])
    frame[lat_col] = _to_float(frame[lat_col])
    frame = frame.dropna(subset=[lon_col, lat_col])
    return gpd.GeoDataFrame(
        frame,
        geometry=gpd.points_from_xy(frame[lon_col], frame[lat_col]),
        crs="EPSG:4326",
    )


def _load_frame(path: Path) -> gpd.GeoDataFrame:
    """Carga un GeoJSON o CSV de BA Data como GeoDataFrame WGS84."""
    is_geojson = path.suffix.lower() in {".geojson", ".json"}
    frame = gpd.read_file(path) if is_geojson else _load_csv(path)

    frame = frame[frame.geometry.notna() & ~frame.geometry.is_empty].copy()
    if frame.crs is None:
        frame = frame.set_crs("EPSG:4326")
    # Los polígonos y líneas se reducen a un punto para ubicar el POI.
    frame["geometry"] = frame.geometry.representative_point()
    return frame.to_crs("EPSG:4326")


def _extract_name(frame: gpd.GeoDataFrame, preferred: str) -> pd.Series:
    """Devuelve la columna de nombre indicada o la primera alternativa válida."""
    for column in (preferred, *NAME_FALLBACKS):
        if column in frame.columns:
            values = frame[column].astype("string").str.strip()
            return values.fillna("")
    return pd.Series("", index=frame.index, dtype="string")


def _build_props(row: pd.Series, subtipo: str) -> str:
    """Arma el JSON de propiedades que consume la app."""
    props: dict[str, str] = {"subtipo": subtipo, "fuente": "gcba"}
    for field in PROPS_FIELDS:
        value = row.get(field)
        if pd.notna(value):
            text = str(value).strip()
            if text:
                props[field] = text
    return json.dumps(props, ensure_ascii=False)


def _normalize(frame: gpd.GeoDataFrame, source: OfficialPoiSource) -> gpd.GeoDataFrame:
    """Reduce un dataset oficial al esquema común de POIs de la app."""
    normalized = frame.copy()
    normalized["nombre"] = _extract_name(normalized, source.nombre_campo)
    normalized["categoria"] = source.categoria
    normalized["props"] = normalized.apply(
        lambda row: _build_props(row, source.subtipo), axis=1
    )
    normalized["dataset"] = source.id
    return normalized[
        ["dataset", "categoria", "nombre", "props", "geometry"]
    ].to_crs("EPSG:4326").reset_index(drop=True)


def _load_source(
    source: OfficialPoiSource,
    cache_dir: Path,
    force: bool,
) -> gpd.GeoDataFrame:
    """Descarga (o reutiliza) y normaliza un dataset oficial."""
    resource = _select_resource(source)
    fmt = str(resource.get("format", "")).lower()
    suffix = ".geojson" if fmt in {"geojson", "json"} else ".csv"
    path = cache_dir / f"{source.id}{suffix}"

    if force or not path.exists():
        _download_file(resource["url"], path)
    else:
        logger.info("Reutilizando %s", path)

    return _normalize(_load_frame(path), source)


def main() -> None:
    """Descarga los POIs oficiales y los guarda en un GeoPackage."""
    parser = argparse.ArgumentParser(description="Descarga los POIs de Buenos Aires Data.")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Vuelve a descargar aunque exista el cache.",
    )
    parser.add_argument(
        "--datasets",
        nargs="+",
        help="Re-descarga solo estos datasets y los mergea con el cache existente.",
    )
    args = parser.parse_args()

    config = load_config()
    configure_logging()
    target = resolve_path(config.rutas.gcba_pois)
    cache_dir = resolve_path(config.rutas.cache) / "gcba"

    available = {source.id: source for source in config.fuentes_oficiales}
    if args.datasets:
        invalid = [name for name in args.datasets if name not in available]
        if invalid:
            raise SystemExit(
                f"Datasets inválidos: {invalid}. Válidos: {list(available)}."
            )
        selected = [available[name] for name in args.datasets]
    else:
        selected = list(available.values())

    if target.exists() and not args.force and not args.datasets:
        logger.info("Los POIs oficiales ya existen en %s. Usá --force.", target)
        return

    frames: list[gpd.GeoDataFrame] = []
    for position, source in enumerate(selected):
        try:
            frames.append(_load_source(source, cache_dir, args.force))
            logger.info("Dataset %s: %s POIs.", source.id, len(frames[-1]))
        except Exception as exc:  # noqa: BLE001 - se reporta y se sigue
            logger.warning("Dataset %s falló: %s", source.id, exc)
        if position < len(selected) - 1:
            time.sleep(REQUEST_PAUSE_S)

    if not frames:
        raise SystemExit("No se descargó ningún POI oficial; no se modificó el cache.")

    new_pois = gpd.GeoDataFrame(
        pd.concat(frames, ignore_index=True),
        geometry="geometry",
        crs=config.crs_geografico,
    )

    if args.datasets and target.exists():
        existing = gpd.read_file(target)
        if "dataset" in existing.columns:
            existing = existing[~existing["dataset"].isin(args.datasets)]
        pois = gpd.GeoDataFrame(
            pd.concat([existing, new_pois], ignore_index=True),
            geometry="geometry",
            crs=config.crs_geografico,
        )
        logger.info("Cache mergeado con los datasets %s.", args.datasets)
    else:
        pois = new_pois

    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f"{target.stem}.tmp{target.suffix}")
    if tmp.exists():
        tmp.unlink()
    pois.to_file(tmp, layer="pois", driver="GPKG")
    tmp.replace(target)
    logger.info("POIs oficiales guardados en %s (%s filas).", target, len(pois))


if __name__ == "__main__":
    main()
