"""Benchmark de fuentes de POI para CABA.

No modifica la app: lee el cache de OSM, consulta Overture Maps y BA Data,
y escribe un informe en ``analysis/poi_benchmark/``.

Uso:
    python scripts/benchmark_pois.py [--force]
"""

from __future__ import annotations

import argparse
import difflib
import logging
import re
import unicodedata
from pathlib import Path
from typing import Any

import geopandas as gpd
import pandas as pd
import requests

from caba15.config import PROJECT_ROOT, load_config
from caba15.utils.logging import configure_logging

logger = logging.getLogger(__name__)

CABA_BBOX = (-34.705, -58.535, -34.525, -58.335)  # sur, oeste, norte, este
OVERTURE_RELEASE = "2026-11-18.0"
OVERTURE_BASE = "http://overturemaps-us-west-2.s3.us-west-2.amazonaws.com"
OVERTURE_PREFIX = f"release/{OVERTURE_RELEASE}/theme=places/type=place/"
OVERTURE_CONFIDENCE = 0.6
MATCH_DISTANCE_M = 50
MATCH_DISTANCE_OFFICIAL_M = 100
NAME_SIMILARITY = 0.5

OUT_DIR = PROJECT_ROOT / "analysis" / "poi_benchmark"
CACHE_DIR = PROJECT_ROOT / "cache" / "benchmark"
CKAN_URL = "https://data.buenosaires.gob.ar/api/3/action/package_show"

DATASETS: dict[str, dict[str, Any]] = {
    "hospitales": {
        "categoria": "salud",
        "subtipo": "hospital",
        "name_contains": "geojson",
    },
    "centros-salud-privados": {
        "categoria": "salud",
        "subtipo": "centro_privado",
        "name_contains": None,
    },
    "farmacias": {
        "categoria": "salud",
        "subtipo": "farmacia",
        "name_contains": None,
    },
    "establecimientos-educativos": {
        "categoria": "educacion",
        "subtipo": "establecimiento",
        "name_contains": "geojson",
    },
    "espacios-verdes": {
        "categoria": "espacios_verdes",
        "subtipo": "publico",
        "name_contains": "publicos geojson",
    },
    "subte-estaciones": {
        "categoria": "transporte",
        "subtipo": "subte",
        "name_contains": "geojson",
    },
    "oferta-establecimientos-gastronomicos": {
        "categoria": "gastronomia",
        "subtipo": "registro",
        "name_contains": "geojson",
    },
    "comisarias-policia-ciudad": {
        "categoria": "oficinas_publicas",
        "subtipo": "comisaria",
        "name_contains": "geojson",
    },
}


def _norm(value: Any) -> str:
    """Normaliza texto para comparar nombres y recursos."""
    text = "" if value is None else str(value)
    text = unicodedata.normalize("NFKD", text)
    text = text.encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def _name_sim(a: Any, b: Any) -> float:
    """Similitud simple entre dos nombres normalizados."""
    left, right = _norm(a), _norm(b)
    if not left or not right:
        return 0.5
    return difflib.SequenceMatcher(None, left, right).ratio()


def _md_table(frame: pd.DataFrame) -> str:
    """Arma una tabla Markdown sin depender de tabulate."""
    if frame.empty:
        return "_Sin datos._"
    columns = [str(column) for column in frame.columns]
    lines = [
        "| " + " | ".join(columns) + " |",
        "| " + " | ".join("---" for _ in columns) + " |",
    ]
    for row in frame.itertuples(index=False):
        values = [str(value).replace("|", "\\|") for value in row]
        lines.append("| " + " | ".join(values) + " |")
    return "\n".join(lines)


def _choose_resource(
    resources: list[dict[str, Any]], name_contains: str | None
) -> dict[str, Any] | None:
    """Elige el mejor recurso descargable (GeoJSON, JSON o CSV)."""
    wanted = _norm(name_contains) if name_contains else None
    candidates = [
        resource
        for resource in resources
        if str(resource.get("format", "")).lower() in {"geojson", "json", "csv"}
    ]
    if wanted:
        filtered = [
            resource
            for resource in candidates
            if wanted in _norm(resource.get("name", ""))
        ]
        if filtered:
            candidates = filtered
    preference = {"geojson": 0, "json": 1, "csv": 2}
    candidates.sort(key=lambda item: preference.get(str(item.get("format", "")).lower(), 9))
    return candidates[0] if candidates else None


def _download_gcba(name: str, spec: dict[str, Any]) -> tuple[Path, dict[str, Any]]:
    """Descarga (o reutiliza) un recurso de BA Data."""
    response = requests.get(CKAN_URL, params={"id": name}, timeout=60)
    response.raise_for_status()
    package = response.json()["result"]
    resource = _choose_resource(package["resources"], spec.get("name_contains"))
    if resource is None:
        raise RuntimeError(f"{name}: sin recurso GeoJSON/JSON/CSV utilizable")
    fmt = str(resource.get("format", "")).lower()
    suffix = ".geojson" if fmt in {"geojson", "json"} else ".csv"
    path = CACHE_DIR / f"{name}{suffix}"
    if not path.exists():
        logger.info("Descargando %s (%s)", name, resource.get("name"))
        data = requests.get(resource["url"], timeout=180)
        data.raise_for_status()
        path.write_bytes(data.content)
    return path, resource


def _load_gcba(path: Path) -> gpd.GeoDataFrame:
    """Carga un GeoJSON o CSV de BA Data como GeoDataFrame WGS84."""
    if path.suffix in {".geojson", ".json"}:
        frame = gpd.read_file(path)
    else:
        try:
            frame = pd.read_csv(
                path, sep=None, engine="python", encoding="utf-8-sig"
            )
        except UnicodeDecodeError:
            frame = pd.read_csv(
                path, sep=None, engine="python", encoding="latin-1"
            )
        lon_col = next(
            (c for c in frame.columns if _norm(c) in {"long", "lon", "longitud", "x"}),
            None,
        )
        lat_col = next(
            (c for c in frame.columns if _norm(c) in {"lat", "latitud", "y"}),
            None,
        )
        if lon_col is None or lat_col is None:
            raise RuntimeError(f"{path.name}: sin columnas de longitud/latitud")
        frame[lon_col] = pd.to_numeric(
            frame[lon_col].astype(str).str.replace(",", ".", regex=False),
            errors="coerce",
        )
        frame[lat_col] = pd.to_numeric(
            frame[lat_col].astype(str).str.replace(",", ".", regex=False),
            errors="coerce",
        )
        frame = frame.dropna(subset=[lon_col, lat_col])
        frame = gpd.GeoDataFrame(
            frame,
            geometry=gpd.points_from_xy(frame[lon_col], frame[lat_col]),
            crs="EPSG:4326",
        )
    if frame.crs is None:
        frame = frame.set_crs("EPSG:4326")
    return frame.to_crs("EPSG:4326")


def _ensure_name(frame: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Agrega una columna ``nombre`` a partir de los campos habituales."""
    frame = frame.copy()
    for column in (
        "nombre",
        "NOMBRE",
        "nombre_est",
        "estacion",
        "nombre_ev",
        "nombre_geo",
        "name",
    ):
        if column in frame.columns:
            frame["nombre"] = frame[column].astype(str)
            return frame
    frame["nombre"] = ""
    return frame


def _to_points(frame: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Convierte polígonos a puntos representativos y limpia geometrías vacías."""
    frame = frame[frame.geometry.notna() & ~frame.geometry.is_empty].copy()
    frame["geometry"] = frame.geometry.representative_point()
    return frame.to_crs("EPSG:4326").reset_index(drop=True)


def _match(
    left: gpd.GeoDataFrame,
    right: gpd.GeoDataFrame,
    distance: float,
) -> dict[str, Any]:
    """Mide solapamiento espacial + nombre entre dos capas de puntos."""
    if left.empty or right.empty:
        return {
            "n_left": len(left),
            "n_right": len(right),
            "matched_left": 0,
            "matched_right": 0,
            "left_only": len(left),
            "right_only": len(right),
            "left_rate": 0.0,
            "right_rate": 0.0,
            "pairs": gpd.GeoDataFrame(),
            "matched_left_idx": set(),
            "matched_right_idx": set(),
        }

    left = left.reset_index(drop=True).to_crs("EPSG:32721")
    right = right.reset_index(drop=True).to_crs("EPSG:32721")
    joined = gpd.sjoin_nearest(
        left[["geometry", "nombre"]],
        right[["geometry", "nombre"]],
        how="inner",
        max_distance=distance,
        distance_col="dist",
    )
    if joined.empty:
        return {
            "n_left": len(left),
            "n_right": len(right),
            "matched_left": 0,
            "matched_right": 0,
            "left_only": len(left),
            "right_only": len(right),
            "left_rate": 0.0,
            "right_rate": 0.0,
            "pairs": joined,
            "matched_left_idx": set(),
            "matched_right_idx": set(),
        }

    joined["sim"] = [
        _name_sim(a, b)
        for a, b in zip(joined["nombre_left"], joined["nombre_right"], strict=False)
    ]
    joined = joined[joined["sim"] >= NAME_SIMILARITY]
    matched_left = set(joined.index.tolist())
    matched_right = set(joined["index_right"].tolist())
    return {
        "n_left": len(left),
        "n_right": len(right),
        "matched_left": len(matched_left),
        "matched_right": len(matched_right),
        "left_only": len(left) - len(matched_left),
        "right_only": len(right) - len(matched_right),
        "left_rate": len(matched_left) / len(left),
        "right_rate": len(matched_right) / len(right),
        "pairs": joined,
        "matched_left_idx": matched_left,
        "matched_right_idx": matched_right,
    }


def _query_overture(force: bool) -> pd.DataFrame:
    """Extrae Overture Places para CABA usando DuckDB sobre S3."""
    output = CACHE_DIR / "overture_caba.csv"
    if output.exists() and not force:
        logger.info("Reutilizando %s", output)
        return pd.read_csv(output)

    try:
        import duckdb  # noqa: PLC0415 - dependencia opcional del benchmark
    except ImportError as exc:
        raise RuntimeError(
            "Falta duckdb. Instalalo con: .venv\\Scripts\\python -m pip install duckdb"
        ) from exc

    south, west, north, east = CABA_BBOX
    listing = requests.get(
        f"{OVERTURE_BASE}/",
        params={"list-type": "2", "prefix": OVERTURE_PREFIX},
        timeout=60,
    )
    listing.raise_for_status()
    keys = re.findall(r"<Key>(.*?)</Key>", listing.text)
    if not keys:
        raise RuntimeError("Overture no devolvió archivos para el release indicado")
    files = ", ".join(f"'{OVERTURE_BASE}/{key}'" for key in keys)
    logger.info(
        "Consultando Overture %s (%s archivos; puede tardar)",
        OVERTURE_RELEASE,
        len(keys),
    )
    connection = duckdb.connect()
    connection.execute("INSTALL spatial; LOAD spatial;")
    connection.execute("INSTALL httpfs; LOAD httpfs;")
    connection.execute("SET s3_region='us-west-2';")
    # DuckDB 2.0.1 falla con TLS contra S3 en este entorno; HTTP funciona.
    connection.execute("SET s3_use_ssl=false;")
    sql = f"""
    COPY (
        SELECT
            id,
            names.primary AS nombre,
            basic_category,
            taxonomy.hierarchy[1] AS top_category,
            taxonomy.primary AS primary_category,
            confidence,
            ST_X(geometry) AS lon,
            ST_Y(geometry) AS lat
        FROM read_parquet([{files}])
        WHERE bbox.xmin BETWEEN {west} AND {east}
          AND bbox.ymin BETWEEN {south} AND {north}
          AND confidence >= {OVERTURE_CONFIDENCE}
    ) TO '{output.as_posix()}' (FORMAT CSV, HEADER);
    """
    connection.execute(sql)
    connection.close()
    logger.info("Overture exportado a %s", output)
    return pd.read_csv(output)


def _map_overture(frame: pd.DataFrame) -> pd.DataFrame:
    """Mapea la taxonomía de Overture a las categorías de la app."""
    green = {
        "park",
        "playground",
        "garden",
        "plaza",
        "urban_park",
        "dog_park",
        "nature_reserve",
    }

    def _map(row: pd.Series) -> str:
        top = _norm(row.get("top_category"))
        basic = _norm(row.get("basic_category"))
        if top == "food and drink":
            return "gastronomia"
        if top == "shopping":
            return "comercios"
        if top == "health care":
            return "salud"
        if top == "education":
            return "educacion"
        if top == "community and government":
            return "oficinas_publicas"
        if top == "travel and transportation":
            return "transporte"
        if basic in {_norm(item) for item in green}:
            return "espacios_verdes"
        return "otros"

    frame = frame.copy()
    frame["categoria"] = frame.apply(_map, axis=1)
    return frame


def _caba_boundary() -> gpd.GeoDataFrame:
    """Obtiene (y cachea) el polígono de CABA; si falla, usa el bbox."""
    path = CACHE_DIR / "caba_boundary.geojson"
    if path.exists():
        return gpd.read_file(path).to_crs("EPSG:4326")
    try:
        import osmnx as ox  # noqa: PLC0415

        boundary = ox.geocode_to_gdf("Ciudad Autónoma de Buenos Aires, Argentina")
        boundary.to_file(path, driver="GeoJSON")
        return boundary.to_crs("EPSG:4326")
    except Exception as exc:  # noqa: BLE001 - fallback deliberado
        logger.warning("No se pudo geocodificar CABA (%s); uso bbox.", exc)
        south, west, north, east = CABA_BBOX
        from shapely.geometry import box  # noqa: PLC0415

        return gpd.GeoDataFrame(
            geometry=[box(west, south, east, north)], crs="EPSG:4326"
        )


def _write_outputs(
    osm_counts: pd.DataFrame,
    overture_counts: pd.DataFrame,
    overture_top: pd.DataFrame,
    gcba_counts: pd.DataFrame,
    overlaps: pd.DataFrame,
    samples: pd.DataFrame,
) -> None:
    """Escribe CSV y el informe Markdown."""
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    osm_counts.to_csv(OUT_DIR / "osm_counts.csv", index=False)
    overture_counts.to_csv(OUT_DIR / "overture_counts.csv", index=False)
    gcba_counts.to_csv(OUT_DIR / "gcba_counts.csv", index=False)
    overlaps.to_csv(OUT_DIR / "overlap.csv", index=False)
    samples.to_csv(OUT_DIR / "samples.csv", index=False)

    sections = [
        "# Benchmark de fuentes de POI — CABA",
        "",
        f"- Fecha: {pd.Timestamp.now().date()}",
        f"- Overture: release `{OVERTURE_RELEASE}`, confianza >= {OVERTURE_CONFIDENCE}",
        f"- BBox: {CABA_BBOX}",
        f"- Matching: {MATCH_DISTANCE_M} m OSM/Overture, "
        f"{MATCH_DISTANCE_OFFICIAL_M} m OSM/BA Data, similitud >= {NAME_SIMILARITY}",
        "",
        "## OSM actual",
        _md_table(osm_counts),
        "",
        "## Overture Places",
        _md_table(overture_counts),
        "",
        "### Top categorías Overture",
        _md_table(overture_top.head(25)),
        "",
        "## BA Data",
        _md_table(gcba_counts),
        "",
        "## Solapamiento",
        _md_table(overlaps),
        "",
        "## Muestras para revisión manual",
        _md_table(samples.head(60)),
        "",
        "## Limitaciones",
        "- OSM y Overture no son verdad terreno: el solapamiento es un proxy.",
        "- Overture incluye duplicados y basura; se filtró por confianza, no se deduplicó.",
        "- BA Data tiene esquemas y vigencias distintas; la comparación es parcial.",
        "- Foursquare OS Places y AllThePlaces no se evaluaron en esta corrida.",
        "- Las licencias deben revisarse antes de publicar datos combinados.",
    ]
    (OUT_DIR / "report.md").write_text("\n".join(sections), encoding="utf-8")


def main() -> None:
    """Ejecuta el benchmark completo."""
    parser = argparse.ArgumentParser(description="Benchmark de POIs de CABA.")
    parser.add_argument("--force", action="store_true", help="Re-descarga todo.")
    args = parser.parse_args()

    configure_logging()
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    config = load_config()
    osm_path = PROJECT_ROOT / config.rutas.pois
    if not osm_path.exists():
        raise SystemExit(f"No existe {osm_path}; corré download_pois.py primero.")
    osm = gpd.read_file(osm_path).to_crs("EPSG:4326")
    osm = _ensure_name(osm)
    osm_counts = (
        osm["categoria"].value_counts().rename_axis("categoria").reset_index(name="count")
    )

    overture = _map_overture(_query_overture(args.force))
    boundary = _caba_boundary()
    overture_points = gpd.GeoDataFrame(
        overture,
        geometry=gpd.points_from_xy(overture["lon"], overture["lat"]),
        crs="EPSG:4326",
    )
    overture_points = gpd.clip(overture_points, boundary, keep_geom_type=False)
    overture_points = overture_points[
        overture_points.geometry.notna() & ~overture_points.geometry.is_empty
    ].reset_index(drop=True)
    overture_counts = (
        overture_points["categoria"]
        .value_counts()
        .rename_axis("categoria")
        .reset_index(name="count")
    )
    overture_top = (
        overture_points.groupby(["top_category", "basic_category"], dropna=False)
        .size()
        .reset_index(name="count")
        .sort_values("count", ascending=False)
    )

    gcba_rows: list[dict[str, Any]] = []
    gcba_frames: dict[str, gpd.GeoDataFrame] = {}
    for name, spec in DATASETS.items():
        try:
            path, resource = _download_gcba(name, spec)
            frame = _ensure_name(_load_gcba(path))
            frame = _to_points(frame)
            gcba_frames[name] = frame
            gcba_rows.append(
                {
                    "dataset": name,
                    "categoria": spec["categoria"],
                    "subtipo": spec["subtipo"],
                    "count": len(frame),
                    "recurso": resource.get("name"),
                }
            )
            logger.info("BA Data %s: %s", name, len(frame))
        except Exception as exc:  # noqa: BLE001 - se reporta y se sigue
            logger.warning("BA Data %s falló: %s", name, exc)
            gcba_rows.append(
                {
                    "dataset": name,
                    "categoria": spec["categoria"],
                    "subtipo": spec["subtipo"],
                    "count": None,
                    "recurso": str(exc),
                }
            )
    gcba_counts = pd.DataFrame(gcba_rows)

    overlap_rows: list[dict[str, Any]] = []
    sample_rows: list[dict[str, Any]] = []

    def _add_overlap(
        categoria: str,
        left: gpd.GeoDataFrame,
        right: gpd.GeoDataFrame,
        left_name: str,
        right_name: str,
        distance: float,
        comparabilidad: str,
    ) -> None:
        left = left.reset_index(drop=True)
        right = right.reset_index(drop=True)
        result = _match(left, right, distance)
        overlap_rows.append(
            {
                "categoria": categoria,
                "fuente_a": left_name,
                "fuente_b": right_name,
                "n_a": result["n_left"],
                "n_b": result["n_right"],
                "matched": result["matched_left"],
                "a_solo": result["left_only"],
                "b_solo": result["right_only"],
                "tasa_a": round(result["left_rate"], 3),
                "tasa_b": round(result["right_rate"], 3),
                "comparabilidad": comparabilidad,
            }
        )
        for source_name, frame, matched_idx in (
            (left_name, left, result["matched_left_idx"]),
            (right_name, right, result["matched_right_idx"]),
        ):
            unmatched = frame[~frame.index.isin(matched_idx)]
            for _, row in unmatched.head(15).iterrows():
                sample_rows.append(
                    {
                        "categoria": categoria,
                        "fuente": source_name,
                        "nombre": row.get("nombre", ""),
                        "lat": round(float(row.geometry.y), 6),
                        "lon": round(float(row.geometry.x), 6),
                        "google_maps": (
                            "https://www.google.com/maps/search/?api=1&query="
                            f"{row.geometry.y},{row.geometry.x}"
                        ),
                    }
                )

    for categoria in ("gastronomia", "comercios", "educacion", "salud"):
        left = osm[osm["categoria"] == categoria]
        right = overture_points[overture_points["categoria"] == categoria]
        _add_overlap(
            categoria,
            left,
            right,
            "OSM",
            "Overture",
            MATCH_DISTANCE_M,
            "parcial",
        )

    if "hospitales" in gcba_frames and "centros-salud-privados" in gcba_frames:
        salud_oficial = pd.concat(
            [gcba_frames["hospitales"], gcba_frames["centros-salud-privados"]],
            ignore_index=True,
        )
        salud_oficial = gpd.GeoDataFrame(
            salud_oficial, geometry="geometry", crs="EPSG:4326"
        )
        _add_overlap(
            "salud",
            osm[osm["categoria"] == "salud"],
            salud_oficial,
            "OSM",
            "BA Data hospitales + privados",
            MATCH_DISTANCE_OFFICIAL_M,
            "parcial",
        )

    if "establecimientos-educativos" in gcba_frames:
        _add_overlap(
            "educacion",
            osm[osm["categoria"] == "educacion"],
            gcba_frames["establecimientos-educativos"],
            "OSM",
            "BA Data educación",
            MATCH_DISTANCE_OFFICIAL_M,
            "parcial",
        )

    if "oferta-establecimientos-gastronomicos" in gcba_frames:
        _add_overlap(
            "gastronomia",
            osm[osm["categoria"] == "gastronomia"],
            gcba_frames["oferta-establecimientos-gastronomicos"],
            "OSM",
            "BA Data gastronomía",
            MATCH_DISTANCE_OFFICIAL_M,
            "parcial",
        )

    if "espacios-verdes" in gcba_frames:
        _add_overlap(
            "espacios_verdes",
            osm[osm["categoria"] == "espacios_verdes"],
            gcba_frames["espacios-verdes"],
            "OSM",
            "BA Data espacios verdes",
            MATCH_DISTANCE_OFFICIAL_M,
            "parcial",
        )

    overlaps = pd.DataFrame(overlap_rows)
    samples = pd.DataFrame(sample_rows)
    _write_outputs(
        osm_counts,
        overture_counts,
        overture_top,
        gcba_counts,
        overlaps,
        samples,
    )
    logger.info("Informe escrito en %s", OUT_DIR / "report.md")
    print(osm_counts.to_string(index=False))
    print(overture_counts.to_string(index=False))
    print(gcba_counts.to_string(index=False))
    print(overlaps.to_string(index=False) if not overlaps.empty else "Sin solapamientos")


if __name__ == "__main__":
    main()
