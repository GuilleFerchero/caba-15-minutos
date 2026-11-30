"""Punto de entrada de la API FastAPI."""

from __future__ import annotations

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from caba15 import __version__
from caba15.api.routes import categorias, health, isochrones
from caba15.config import PROJECT_ROOT, Settings, load_config, resolve_path
from caba15.utils.logging import configure_logging

STATIC_DIR = PROJECT_ROOT / "static"

configure_logging(Settings().log_level)
logger = logging.getLogger(__name__)

config = load_config()
logger.info("Cache de red peatonal: %s", resolve_path(config.rutas.grafo))
logger.info("Cache de POIs: %s", resolve_path(config.rutas.pois))

app = FastAPI(
    title="caba-15-minutos",
    description="Isocronas caminables y accesibilidad de servicios en CABA.",
    version=__version__,
)

# CORS abierto solo para desarrollo local.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(categorias.router, prefix="/api/v1")
app.include_router(isochrones.router, prefix="/api/v1")

if STATIC_DIR.exists():
    # El montaje raíz va al final para no tapar las rutas de la API.
    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
else:
    logger.warning("No se encontró el directorio estático: %s", STATIC_DIR)
