# CABA en 15 minutos

Analizador de accesibilidad peatonal para la Ciudad Autónoma de Buenos Aires.
El usuario hace clic en un punto del mapa y la API calcula las isocronas
caminables de **5, 10 y 15 minutos**, mostrando qué hospitales, escuelas,
estaciones de subte/tren y espacios verdes quedan dentro de cada una.

## Stack

- **Backend**: FastAPI + Uvicorn.
- **Motor geoespacial**: OSMnx, GeoPandas, Shapely, NetworkX.
- **Frontend**: HTML/CSS/JS vanilla + Leaflet por CDN (sin build step).

## Estructura

```text
caba-15-minutos/
├── config/settings.yaml        # CRS, velocidad, isocronas y categorías de POI
├── data/                       # raw (no se modifica) / interim / processed
├── notebooks/                  # exploración geoespacial
├── scripts/                    # descarga y cache de red y POIs
├── src/caba15/
│   ├── api/                    # FastAPI: main, schemas y rutas
│   ├── geo/                    # grafo, isocronas, POIs y proyecciones
│   └── utils/                  # logging y helpers
├── static/                     # mapa Leaflet
└── tests/                      # pruebas de API y de humo del motor
```

## Puesta en marcha

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
Copy-Item .env.example .env
uvicorn caba15.api.main:app --reload
```

Abrí <http://127.0.0.1:8000>.

## Preparar los datos

```powershell
python scripts/download_graph.py
python scripts/download_pois.py
```

Ambos scripts guardan el resultado en `cache/` (no versionado). Si ya existe el
cache, no vuelven a descargar salvo que se use `--force`.

## API

| Método | Ruta | Descripción |
|---|---|---|
| `GET` | `/health` | Estado del servicio. |
| `GET` | `/api/v1/isochrones?lat&lon&minutes` | Isocronas caminables y POIs alcanzables. |

Respuesta (`IsochroneResponse`):

```json
{
  "origin": { "lat": -34.6037, "lon": -58.3816 },
  "isochrones": [
    { "minutes": 5, "geometry": { "type": "Polygon", "coordinates": [] } }
  ],
  "pois": {
    "hospitales": [],
    "escuelas": [],
    "transporte": [],
    "espacios_verdes": []
  }
}
```

## Estado actual

El motor geoespacial está implementado: calcula isocronas de 5, 10 y 15 minutos
sobre la red peatonal real y filtra los POIs dentro de cada polígono. El endpoint
`/api/v1/isochrones` responde `200` si existe el cache local de red y POIs, o
`503` con instrucciones para generarlo. No se devuelven datos simulados.

Cada POI incluye en `props.minutos` el primer minuto de isocrona que lo alcanza.

## Subagentes de opencode

En `.opencode/agents/` viven tres subagentes especializados, con permisos de
escritura y ejecución en modo `ask`:

- `geo-engine.md`: motor geoespacial.
- `backend-api.md`: API FastAPI.
- `frontend-map.md`: mapa Leaflet.

> Después de crear o editar estos archivos hay que reiniciar opencode para que
> los cargue.

## Datos y licencia

Datos de OpenStreetMap (© colaboradores de OpenStreetMap), disponibles bajo la
licencia [ODbL](https://opendatacommons.org/licenses/odbl/). Las descargas se
guardan en `cache/` y no se versionan. El directorio `data/raw/` no se modifica.
