"""Configuración tipada del proyecto.

Lee ``config/settings.yaml`` y permite sobrescribir rutas simples mediante
variables de entorno con prefijo ``CABA15_``.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SETTINGS_PATH = PROJECT_ROOT / "config" / "settings.yaml"


class PoiCategory(BaseModel):
    """Definición de una categoría de punto de interés (tags de OSM).

    ``tags`` admite varias claves de OSM por categoría, por ejemplo
    ``{"amenity": ["restaurant", "cafe"], "shop": ["supermarket"]}``.
    """

    etiqueta: str
    icono: str = "📍"
    color: str = "#455a64"
    tags: dict[str, list[str]] = Field(default_factory=dict)


class CityConfig(BaseModel):
    """Datos de la ciudad a analizar."""

    nombre: str
    bbox_override: list[float] | None = None


class OfficialPoiSource(BaseModel):
    """Dataset de POIs oficiales descargado de Buenos Aires Data (CKAN).

    Args:
        id: Identificador del paquete en ``data.buenosaires.gob.ar``.
        categoria: Categoría de la app a la que se asigna.
        subtipo: Tipo específico que se guarda en ``props.subtipo``.
        nombre_campo: Columna del dataset que se usa como nombre visible.
        filtro: Texto opcional para elegir el recurso dentro del paquete.
    """

    id: str
    categoria: str
    subtipo: str
    nombre_campo: str = "nombre"
    filtro: str | None = None


class PathsConfig(BaseModel):
    """Rutas de cache y datos derivados."""

    cache: str = "cache"
    grafo: str = "cache/caba_walk.graphml"
    pois: str = "cache/pois_caba.gpkg"
    bus_stops: str = "cache/bus_stops.gpkg"
    bus_routes: str = "cache/bus_routes.gpkg"
    gcba_pois: str = "cache/gcba_pois.gpkg"
    renabap: str = "cache/renabap_caba.geojson"


class ColectivosConfig(BaseModel):
    """Parámetros de la capa de colectivos del export estático.

    Args:
        distancia_parada_logica_m: Distancia máxima entre postes que comparten
            una línea para agruparlos en una sola parada lógica.
        simplificar_recorridos_m: Tolerancia de simplificación de los trazados.
    """

    distancia_parada_logica_m: float = 60.0
    simplificar_recorridos_m: float = 10.0


class AppConfig(BaseModel):
    """Configuración completa validada desde el YAML."""

    crs_geografico: str = "EPSG:4326"
    crs_metrico: str = "EPSG:32721"
    velocidad_caminata_kmh: float = 4.8
    isocronas_minutos: list[int] = Field(default_factory=lambda: [5, 10, 15])
    isocrona_ratio_concavidad: float = 0.3
    ciudad: CityConfig
    rutas: PathsConfig = Field(default_factory=PathsConfig)
    colectivos: ColectivosConfig = Field(default_factory=ColectivosConfig)
    categorias_poi: dict[str, PoiCategory] = Field(default_factory=dict)
    fuentes_oficiales: list[OfficialPoiSource] = Field(default_factory=list)


class Settings(BaseSettings):
    """Ajustes de entorno que no viven en el YAML."""

    model_config = SettingsConfigDict(
        env_prefix="CABA15_",
        env_file=".env",
        extra="ignore",
    )

    log_level: str = "INFO"
    cache_dir: str | None = None


def _read_yaml(path: Path) -> dict[str, Any]:
    """Lee un YAML y devuelve un diccionario (vacío si el archivo es nulo)."""
    with path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


@lru_cache(maxsize=1)
def load_config(path: Path | None = None) -> AppConfig:
    """Carga y valida la configuración desde el YAML (cacheada en memoria)."""
    settings_path = path or DEFAULT_SETTINGS_PATH
    raw = _read_yaml(settings_path)
    config = AppConfig.model_validate(raw)

    env = Settings()
    if env.cache_dir:
        cache = Path(env.cache_dir)
        config.rutas.cache = str(cache)
        config.rutas.grafo = str(cache / "caba_walk.graphml")
        config.rutas.pois = str(cache / "pois_caba.gpkg")
        config.rutas.bus_stops = str(cache / "bus_stops.gpkg")
        config.rutas.bus_routes = str(cache / "bus_routes.gpkg")
        config.rutas.gcba_pois = str(cache / "gcba_pois.gpkg")
        config.rutas.renabap = str(cache / "renabap_caba.geojson")
    return config


def resolve_path(relative: str) -> Path:
    """Resuelve una ruta relativa contra la raíz del proyecto."""
    path = Path(relative)
    return path if path.is_absolute() else PROJECT_ROOT / path
