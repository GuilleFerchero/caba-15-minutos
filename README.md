# CABA en 15 minutos

Analizador de accesibilidad peatonal para la Ciudad Autónoma de Buenos Aires.
El usuario hace clic en cualquier punto del mapa y ve la **isocrona de 15
minutos a pie** con todos los servicios alcanzables, una barra lateral para
filtrarlos y un gráfico de torta o barras con la composición del área. También
incluye capas opcionales de colectivos y de barrios populares del ReNaBaP.

**Demo:** <https://guilleferchero.github.io/caba-15-minutos/>

La aplicación publicada es **100 % estática**: las isocronas se precomputan
sobre una grilla de 200 m y se sirven como JSON desde GitHub Pages o Vercel.
El backend FastAPI queda disponible para desarrollo y análisis.

## Stack

- **Datos estáticos**: `src/caba15/static_export.py` + `scripts/build_static.py`.
- **Motor geoespacial**: OSMnx, GeoPandas, Shapely, NetworkX.
- **Backend opcional**: FastAPI + Uvicorn.
- **Frontend**: HTML/CSS/JS vanilla + Leaflet, Turf.js y Chart.js por CDN (sin build step).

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
│   ├── static_export.py        # grilla, isocronas y export JSON
│   └── utils/                  # logging y helpers
├── static/                     # app estática (HTML/CSS/JS + data/)
│   └── data/                   # grid, chunks de isocronas y POIs generados
└── tests/                      # pruebas de API, motor y export estático
```

## Puesta en marcha

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
Copy-Item .env.example .env

# Datos base y export estático
python scripts/download_graph.py
python scripts/download_pois.py
python scripts/download_gcba_pois.py
python scripts/download_bus_stops.py
python scripts/download_bus_routes.py
python scripts/download_renabap.py
python scripts/build_static.py --force

# Vista previa de la app estática
python -m http.server 8000 --directory static
```

Abrí <http://127.0.0.1:8000> para ver la app estática. Para levantar también la
API de desarrollo: `uvicorn caba15.api.main:app --reload`.

## Preparar los datos

```powershell
python scripts/download_graph.py
python scripts/download_pois.py
python scripts/download_gcba_pois.py
python scripts/download_bus_stops.py
python scripts/download_bus_routes.py
python scripts/download_renabap.py
```

Los scripts guardan el resultado en `cache/` (no versionado). Si ya existe el
cache, no vuelven a descargar salvo que se use `--force`. Para regenerar solo
algunas categorías sin volver a bajar todo OSM:

```powershell
python scripts/download_pois.py --force --categorias transporte
```

El export estático se genera con:

```powershell
python scripts/build_static.py --force
```

Parámetros útiles: `--cell-size` (200 m por defecto), `--minutes` (15),
`--simplify` (25 m), `--max-snap` y `--chunk-cells`. Las paradas de colectivo
se incluyen por defecto; para generar un export más liviano sin ellas:

```powershell
python scripts/build_static.py --force --sin-paradas
```

La **capa de colectivos** (paradas lógicas + recorridos por línea) se exporta
siempre que existan los caches. Para regenerar solo esa capa:

```powershell
python scripts/build_static.py --solo-colectivos
```

`--simplify-lineas` ajusta la tolerancia de simplificación de los trazados
(10 m por defecto).

La **capa de barrios populares** se genera desde el GeoJSON oficial del ReNaBaP.
El downloader filtra los 49 barrios de CABA (~80.500 familias) y guarda el cache
`cache/renabap_caba.geojson`; el export simplifica los polígonos a 15 m y genera
`static/data/renabap.json` (~19 KB):

```powershell
python scripts/download_renabap.py
python scripts/build_static.py --solo-renabap
```

La capa está apagada por defecto en la app y se carga recién al activar
**Barrios populares**. Cada polígono muestra nombre, comuna, localidad y
cantidad aproximada de familias; los límites son aproximados.

## Publicación

**GitHub Pages**: el workflow `.github/workflows/deploy-pages.yml` publica
`static/` en cada push a `main`. La app está en
<https://guilleferchero.github.io/caba-15-minutos/>. En el plan gratuito Pages
solo funciona en repos públicos y el `GITHUB_TOKEN` no puede crear el sitio:
la primera vez hay que habilitarlo en Settings → Pages → Source "GitHub
Actions".

**Vercel**: importá el repositorio desde la raíz; `vercel.json` ya indica
`outputDirectory: "static"`. Si lo configurás a mano, dejá el Root Directory
en la raíz y el Output Directory en `static`.

Los datos de `static/data/` se versionan para que el deploy no dependa del
cache local ni de volver a descargar OSM.

## Categorías

| key | Etiqueta | Icono | Qué incluye |
|---|---|---|---|
| `salud` | Salud | 🏥 | Hospitales y clínicas (OSM + BA Data: hospitales, centros privados y farmacias). |
| `educacion` | Educación | 🎓 | Escuelas, universidades, institutos y jardines (OSM + BA Data). |
| `transporte` | Transporte | 🚌 | Subte y tren (OSM + BA Data subte). Paradas de colectivo opcionales. |
| `espacios_verdes` | Espacios verdes | 🌳 | Parques, plazas, jardines y juegos (OSM + BA Data espacios públicos). |
| `gastronomia` | Gastronomía | 🍽️ | Restaurantes, cafés, bares y locales de comida (solo OSM). |
| `comercios` | Comercios | 🛒 | Supermercados y comercios minoristas (solo OSM). |
| `oficinas_publicas` | Oficinas públicas | 🏛️ | Oficinas administrativas y servicios públicos (OSM + BA Data comisarías). |

Cada categoría admite varios tags de OSM (`config/settings.yaml`) y se descarga
deduplicando por `osmid`. Además de OSM, `download_gcba_pois.py` baja datasets
oficiales de Buenos Aires Data (farmacias, hospitales, centros de salud privados,
establecimientos educativos, espacios verdes, estaciones de subte y comisarías).
Al cargar el cache, los oficiales se suman solo si no duplican un POI de OSM de
la misma categoría a menos de 50 m y con nombre similar; los que se agregan
llevan `props.fuente = "gcba"` y `props.subtipo`. Gastronomía se deja fuera por
ahora porque OSM ya la cubre mejor. Para re-descargar un subconjunto:

```powershell
python scripts/download_gcba_pois.py --force --datasets farmacias subte-estaciones
```

Las paradas de colectivo **no** vienen de OSM: se descargan del CSV oficial
"Colectivos: paradas" de Buenos Aires Data y se suman a `transporte` al cargar el
cache. Cada parada expone en `props.lineas` la lista
de `{linea, sentido}` (sentido `Ida`/`Vuelta`).

El export estático **incluye las paradas de colectivo dentro de `transporte`**
(suman ~6.059 POIs y engordan el JSON de esa categoría). El flag `--sin-paradas`
permite generar un export más liviano sin ellas; el endpoint de la API también
las devuelve.

Al cargarlas (API, export y capa de colectivos), los postes a ≤60 m que
comparten alguna línea se fusionan en una **parada lógica** (`colectivos.
distancia_parada_logica_m`): 7.011 postes quedan en 6.059 paradas. Así la ida y
la vuelta de una línea a la misma altura se muestran juntas en un solo marcador
con `props.lineas` (p. ej. `Línea 12 · ida y vuelta`), sin duplicar puntos.

La app publicada tiene además una sección **Colectivos** propia, apagada por
defecto:

- **Paradas dentro de la isocrona**: marcador propio (chico, coloreado según
  cuántas líneas paran) con cluster; reutiliza las paradas lógicas y se filtra
  a la vez por bbox y por el polígono de la isocrona. Si esta capa está activa,
  sus marcadores reemplazan a los de `transporte` para no duplicar puntos.
- **Ver línea**: selector con autocompletado que dibuja bajo demanda los
  trazados oficiales de la línea elegida (ida sólida, vuelta punteada) y hace
  zoom a su recorrido. El color aproxima la **librea de la línea** con un mapa
  manual (`src/caba15/livery.py`); las libreas de dos tonos se dibujan con un
  contorno del segundo color y el tooltip indica librea y empresa. La leyenda
  inferior aclara sentidos y color.

Los recorridos salen de dos fuentes oficiales combinadas por `download_bus_routes.py`
en `cache/bus_routes.gpkg`:

- **AMBA** (Secretaría de Transporte, datos.gob.ar, KML jun-2022): 1.128
  trayectos de 138 líneas en toda el área metropolitana, con la razón social de
  la empresa operadora (`Razon_soci`). El export combinado actual tiene 1.138
  trayectos de 139 líneas.
- **CABA** (Buenos Aires Data, GeoJSON 2019): solo aporta las líneas ausentes en
  el KML (hoy `EBUS`, asignada a `GCBA` porque el GeoJSON no trae empresa).

Cada línea pertenece a una sola empresa (90 empresas para las 138 líneas del
KML). La exportación guarda `empresa`, `color`, `banda` y `librea`: color y
banda salen de un mapa manual de libreas aproximadas (`src/caba15/livery.py`),
no de un dataset oficial. Las líneas blancas llevan un borde oscuro y las de dos
tonos un contorno; las líneas sin librea cargada usan el color estable por
empresa como fallback.

Los archivos `static/data/colectivos/{paradas,lineas,index}.json` pesan ~2,5 MB
(0,30 MB comprimidos) y `lineas.json` se descarga recién al pedir una línea.

## Fuentes de datos

| Fuente | Qué aporta | Licencia |
|---|---|---|
| [OpenStreetMap](https://www.openstreetmap.org/copyright) | POIs, red peatonal y tiles del mapa. | [ODbL](https://opendatacommons.org/licenses/odbl/) |
| [Buenos Aires Data](https://data.buenosaires.gob.ar/) | POIs oficiales (farmacias, hospitales, centros de salud privados, establecimientos educativos, espacios verdes, estaciones de subte y comisarías), paradas de colectivo y recorridos de las líneas que faltan en AMBA. | CC-BY-2.5-AR |
| [Secretaría de Transporte (datos.gob.ar)](https://datos.gob.ar/dataset/recorridos-de-servicios-de-colectivos-amba) | Recorridos (trazados) de colectivos de AMBA. | [CC-BY-4.0](https://creativecommons.org/licenses/by/4.0/) |
| [ReNaBaP (SISU)](https://www.argentina.gob.ar/obras-publicas/sisu/renabap) | Polígonos y familias de los barrios populares de CABA. | Consultar términos en el sitio oficial. |

Overture Maps se evaluó en el [benchmark de fuentes](analysis/poi_benchmark/report.md)
pero **no** se usa en la app publicada.

## API

| Método | Ruta | Descripción |
|---|---|---|
| `GET` | `/health` | Estado del servicio. |
| `GET` | `/api/v1/categorias` | Metadatos (etiqueta, icono, color) de las categorías. |
| `GET` | `/api/v1/isochrones?lat&lon&minutes&categorias` | Isocronas caminables y POIs alcanzables. |

El parámetro `categorias` es opcional y acepta keys separadas por coma
(ej.: `categorias=transporte` o `categorias=comercios,gastronomia`). Si se omite
devuelve todas; una key inválida responde `422`.

Respuesta (`IsochroneResponse`), con el filtro `categorias=transporte,comercios`:

```json
{
  "origin": { "lat": -34.6037, "lon": -58.3816 },
  "isochrones": [
    { "minutes": 5, "geometry": { "type": "Polygon", "coordinates": [] } }
  ],
  "pois": {
    "comercios": [],
    "transporte": [
      {
        "nombre": "1524 DEFENSA",
        "categoria": "transporte",
        "lat": -34.625,
        "lon": -58.371,
        "props": {
          "lineas": [{ "linea": "22", "sentido": "Vuelta" }],
          "minutos": 5
        }
      }
    ]
  }
}
```

## Estado actual

El motor geoespacial calcula isocronas de 5, 10 y 15 minutos sobre la red
peatonal real y filtra los POIs dentro de cada polígono. El endpoint
`/api/v1/isochrones` sigue disponible para desarrollo y responde `200` si
existe el cache local, o `503` con instrucciones para generarlo.

La app publicada usa un export precomputado:

- **Grilla de 200 m** sobre la red peatonal (5.222 celdas con cobertura).
- Un **chunk de polígonos** por bloque de 10x10 celdas; el navegador baja solo
  el chunk de la celda clickeada.
- **Conteos por categoría** en cada celda para dibujar el gráfico sin descargar
  los POIs.
- **POIs por categoría** en GeoJSON, con carga diferida y filtrado en el
  navegador con Turf.js.
- **Barra lateral** con filtros, tabla de proporciones y gráfico de torta o
  barras (Chart.js). El clic se ajusta a la celda más cercana y el mapa hace
  zoom a la isocrona.
- **Distancia en los popups**: metros y cuadras aproximadas en línea recta
  (1 cuadra ≈ 100 m) desde el punto elegido.
- **Colectivos**: capa separada con paradas lógicas dentro de la isocrona y
  selector de línea con trazados simplificados bajo demanda, coloreados con una
  librea aproximada por línea (fallback por empresa si falta el dato).

Con el export por defecto (paradas incluidas en `transporte`) son 26.845 POIs.
El pie del panel muestra la **fecha de actualización de los datos**, que sale
del campo `generado` de `static/data/grid.json` (se genera al correr
`python scripts/build_static.py --force`). Los datos de `static/data/` se
versionan; `cache/` no.

Para actualizar la base de datos:

```powershell
python scripts/download_pois.py --force
python scripts/download_gcba_pois.py --force
python scripts/download_bus_stops.py --force
python scripts/download_renabap.py --force
python scripts/download_bus_routes.py --force   # trimestral
python scripts/build_static.py --force
```

`download_pois.py` prueba instancias alternativas de Overpass si la principal
falla (se puede fijar la lista con la variable `OVERPASS_URLS`, separada por
comas).

## Subagentes de opencode

En `.opencode/agents/` viven tres subagentes especializados, con permisos de
escritura y ejecución en modo `ask`:

- `geo-engine.md`: motor geoespacial.
- `backend-api.md`: API FastAPI.
- `frontend-map.md`: mapa Leaflet.

> Después de crear o editar estos archivos hay que reiniciar opencode para que
> los cargue.

## Licencias

- **OpenStreetMap**: POIs, red peatonal y tiles © colaboradores de OpenStreetMap,
  bajo [ODbL](https://opendatacommons.org/licenses/odbl/).
- **Buenos Aires Data**: paradas de colectivo, recorridos faltantes y POIs
  oficiales bajo CC-BY-2.5-AR.
- **Secretaría de Transporte (datos.gob.ar)**: recorridos de colectivos de AMBA
  bajo CC-BY-4.0.

Las descargas se guardan en `cache/` y no se versionan. El directorio `data/raw/`
no se modifica.

## Autor

Guille Ferchero

- Mail: [guilleferchero@gmail.com](mailto:guilleferchero@gmail.com)
- LinkedIn: <https://www.linkedin.com/in/guilleferchero/>
- GitHub: <https://github.com/GuilleFerchero>
