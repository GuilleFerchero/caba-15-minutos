"""Genera los datos estáticos para publicar la app en GitHub Pages o Vercel.

Uso:
    python scripts/build_static.py [--force] [--cell-size 200] [--minutes 15]
    python scripts/build_static.py --solo-renabap

Requiere el cache de red peatonal y POIs (ver scripts/download_graph.py y
scripts/download_pois.py).
"""

from __future__ import annotations

import argparse
import json
import logging

from caba15.config import load_config
from caba15.static_export import (
    DEFAULT_OUTPUT_DIR,
    export_colectivos_data,
    export_renabap_data,
    export_static_data,
)
from caba15.utils.logging import configure_logging

logger = logging.getLogger(__name__)


def main() -> None:
    """Ejecuta la exportación estática con los parámetros de la línea de comandos."""
    parser = argparse.ArgumentParser(description="Genera los datos estáticos de la app.")
    parser.add_argument(
        "--output",
        default=DEFAULT_OUTPUT_DIR,
        help=f"Carpeta de salida (por defecto {DEFAULT_OUTPUT_DIR}).",
    )
    parser.add_argument(
        "--cell-size",
        type=float,
        default=200.0,
        help="Separación de la grilla en metros (por defecto 200).",
    )
    parser.add_argument(
        "--chunk-cells",
        type=int,
        default=10,
        help="Celdas por lado en cada archivo de chunk (por defecto 10).",
    )
    parser.add_argument(
        "--minutes",
        type=int,
        default=15,
        help="Minutos de la isocrona a precomputar (por defecto 15).",
    )
    parser.add_argument(
        "--simplify",
        type=float,
        default=25.0,
        help="Tolerancia de simplificación en metros (por defecto 25).",
    )
    parser.add_argument(
        "--max-snap",
        type=float,
        default=200.0,
        help="Distancia máxima al nodo de red para incluir una celda (por defecto 200 m).",
    )
    parser.add_argument(
        "--sin-paradas",
        dest="con_paradas",
        action="store_false",
        help="Omite las paradas de colectivo de la categoría transporte.",
    )
    parser.add_argument(
        "--simplify-lineas",
        type=float,
        default=None,
        help="Simplificación de los recorridos de colectivo en metros (10 por defecto).",
    )
    parser.add_argument(
        "--solo-colectivos",
        action="store_true",
        help="Genera solo la capa de colectivos (paradas lógicas, recorridos e índice).",
    )
    parser.add_argument(
        "--solo-renabap",
        action="store_true",
        help="Genera solo la capa de barrios populares del ReNaBaP.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Regenera aunque exista el export anterior.",
    )
    args = parser.parse_args()

    config = load_config()
    configure_logging()
    logger.info(
        "Exportando isocrona de %s min (velocidad %.1f km/h) a %s",
        args.minutes,
        config.velocidad_caminata_kmh,
        args.output,
    )

    if args.solo_colectivos:
        colectivos = export_colectivos_data(args.output, simplify_m=args.simplify_lineas)
        print(json.dumps({"colectivos": colectivos}, ensure_ascii=False, indent=2))
        return

    if args.solo_renabap:
        renabap = export_renabap_data(args.output)
        print(json.dumps({"renabap": renabap}, ensure_ascii=False, indent=2))
        return

    summary = export_static_data(
        args.output,
        cell_size_m=args.cell_size,
        chunk_cells=args.chunk_cells,
        minutes=args.minutes,
        simplify_m=args.simplify,
        max_snap_m=args.max_snap,
        force=args.force,
        include_bus_stops=args.con_paradas,
        routes_simplify_m=args.simplify_lineas,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
