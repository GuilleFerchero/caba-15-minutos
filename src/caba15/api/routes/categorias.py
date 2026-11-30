"""Endpoint con los metadatos de las categorías de POI."""

from __future__ import annotations

from fastapi import APIRouter

from caba15.api.schemas import PoiCategoryInfo
from caba15.config import load_config

router = APIRouter(prefix="/categorias", tags=["categorías"])


@router.get("", response_model=list[PoiCategoryInfo])
def get_categorias() -> list[PoiCategoryInfo]:
    """Devuelve las categorías configuradas con su etiqueta, icono y color."""
    config = load_config()
    return [
        PoiCategoryInfo(
            key=key,
            etiqueta=categoria.etiqueta,
            icono=categoria.icono,
            color=categoria.color,
        )
        for key, categoria in config.categorias_poi.items()
    ]
