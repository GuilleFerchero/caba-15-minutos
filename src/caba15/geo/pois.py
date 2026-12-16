"""Carga y filtrado de puntos de interés (POIs) desde el cache local."""

from __future__ import annotations

import json
import logging
from functools import lru_cache
from pathlib import Path
from typing import Any

import geopandas as gpd
import pandas as pd
from shapely.geometry.base import BaseGeometry

from caba15.config import load_config, resolve_path
from caba15.geo.bus_stops import load_bus_stops
from caba15.geo.official_pois import load_official_pois, merge_with_osm

logger = logging.getLogger(__name__)


class PoisNotFoundError(FileNotFoundError):
    """Se lanza cuando el cache de POIs no existe."""


def pois_path() -> Path:
    """Devuelve la ruta absoluta del GeoPackage de POIs."""
    return resolve_path(load_config().rutas.pois)


@lru_cache(maxsize=2)
def load_pois(include_bus_stops: bool = True) -> gpd.GeoDataFrame:
    """Carga los POIs cacheados y, opcionalmente, suma las paradas de colectivo.

    Args:
        include_bus_stops: Si es ``False`` omite las paradas de colectivo, lo
            que permite exportar una versión más liviana del mapa.
    """
    path = pois_path()
    if not path.exists():
        raise PoisNotFoundError(
            f"No existen los POIs en {path}. "
            "Ejecutá 'python scripts/download_pois.py' primero."
        )
    logger.info("Cargando POIs desde %s", path)
    pois = gpd.read_file(path)
    if "props" not in pois.columns:
        pois["props"] = None

    # Los POIs oficiales completan a OSM sin duplicar los que ya existen.
    pois = merge_with_osm(pois, load_official_pois())

    if not include_bus_stops:
        logger.info("Paradas de colectivo omitidas por configuración")
        return pois

    bus_stops = load_bus_stops()
    if not bus_stops.empty:
        bus_stops = bus_stops.to_crs(pois.crs).copy()
        bus_stops["categoria"] = "transporte"
        raw_props = (
            bus_stops["props"] if "props" in bus_stops.columns else [None] * len(bus_stops)
        )
        bus_stops["props"] = [_mark_bus_stop(raw) for raw in raw_props]
        pois = gpd.GeoDataFrame(
            pd.concat([pois, bus_stops], ignore_index=True),
            crs=pois.crs,
        )
        logger.info("Paradas de colectivo sumadas a transporte: %s", len(bus_stops))
    return pois


def _mark_bus_stop(raw: Any) -> str:
    """Agrega ``parada_colectivo`` a las props de una parada de colectivo.

    El frontend usa la marca para no duplicar el marcador cuando la capa
    específica de paradas está activa.
    """
    props: dict[str, Any] = {}
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            parsed = None
        if isinstance(parsed, dict):
            props = parsed
    props["parada_colectivo"] = True
    return json.dumps(props, ensure_ascii=False)


def filter_pois_within(
    pois: gpd.GeoDataFrame,
    polygon: BaseGeometry,
    categories: list[str] | None = None,
) -> gpd.GeoDataFrame:
    """Devuelve los POIs dentro de un polígono, opcionalmente por categoría.

    Ambos objetos deben compartir el mismo CRS.
    """
    selected = pois
    if categories and "categoria" in pois.columns:
        selected = pois[pois["categoria"].isin(categories)]
    return selected[selected.within(polygon)]


def collect_pois_by_isochrone(
    pois: gpd.GeoDataFrame,
    isochrones: gpd.GeoDataFrame,
    categorias: list[str] | None = None,
) -> dict[str, list[dict[str, Any]]]:
    """Agrupa POIs por categoría y anota el primer minuto que los alcanza.

    Args:
        pois: POIs con columnas ``categoria`` y ``nombre``.
        isochrones: Polígonos en el CRS métrico con columna ``minutes``.
        categorias: Subconjunto de categorías a devolver. ``None`` devuelve
            todas las configuradas.

    Returns:
        Diccionario por categoría con features listas para el contrato de la
        API. Cada POI incluye en ``props`` el minuto mínimo que lo contiene.
    """
    config = load_config()
    selected_categories = categorias or list(config.categorias_poi)
    if categorias:
        pois = pois[pois["categoria"].isin(categorias)]

    projected = pois.to_crs(isochrones.crs).copy()
    # Se clasifica por el punto representativo, igual que el marcador dibujado.
    projected["geometry"] = projected.geometry.representative_point()

    # Índice de POI -> primer minuto de isocrona que lo contiene.
    assigned: dict[int, int] = {}
    for _, isochrone in isochrones.sort_values("minutes").iterrows():
        inside = projected[projected.within(isochrone.geometry)]
        for index in inside.index:
            assigned.setdefault(index, int(isochrone["minutes"]))

    result: dict[str, list[dict[str, Any]]] = {
        categoria: [] for categoria in selected_categories
    }
    if not assigned:
        return result

    selected = projected.loc[list(assigned)].copy()
    selected["minutos"] = [assigned[index] for index in selected.index]
    selected_wgs = selected.to_crs(config.crs_geografico)

    for _, row in selected_wgs.iterrows():
        categoria = str(row["categoria"])
        nombre = row["nombre"] if isinstance(row["nombre"], str) else None
        extra_props: dict[str, Any] = {}
        raw_props = row.get("props")
        if isinstance(raw_props, str) and raw_props.strip():
            try:
                parsed = json.loads(raw_props)
            except json.JSONDecodeError:
                logger.warning("props inválidas para %s: %r", nombre, raw_props)
            else:
                if isinstance(parsed, dict):
                    extra_props = parsed
        result.setdefault(categoria, []).append(
            {
                "nombre": nombre,
                "categoria": categoria,
                "lat": float(row.geometry.y),
                "lon": float(row.geometry.x),
                "props": {**extra_props, "minutos": int(row["minutos"])},
            }
        )
    return result
