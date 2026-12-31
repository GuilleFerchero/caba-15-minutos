/**
 * Mapa estático de isocronas caminables de CABA.
 *
 * No hay backend: el navegador busca la celda precomputada más cercana al clic,
 * descarga su chunk de polígonos y filtra los POIs de las categorías tildadas.
 */

"use strict";

const DATA_BASE = "data";
const GRID_URL = `${DATA_BASE}/grid.json`;
const CATEGORIES_URL = `${DATA_BASE}/categorias.json`;
const CHUNKS_DIR = `${DATA_BASE}/chunks`;
const POIS_DIR = `${DATA_BASE}/pois`;
const COLECTIVOS_DIR = `${DATA_BASE}/colectivos`;
const RENABAP_URL = `${DATA_BASE}/renabap.json`;

const MAP_CENTER = [-34.6037, -58.3816];
const MAP_ZOOM = 12;
const MAX_SNAP_M = 1500;
const METERS_PER_BLOCK = 100;
const BUS_COLOR = "#6a1b9a";
const DEFAULT_BUS_INFO =
  "Un marcador por parada: ida y vuelta del mismo lugar van juntas. " +
  "El color del recorrido aproxima la librea de la línea; si no hay dato, " +
  "usa el color de la empresa operadora.";
const DEFAULT_RENABAP_INFO =
  "Polígonos aproximados de los barrios populares de CABA. Hacé clic en uno " +
  "para ver su nombre y cantidad de familias.";
const ISO_STYLE = {
  color: "#1b5e20",
  weight: 2,
  opacity: 0.9,
  fillColor: "#43a047",
  fillOpacity: 0.12,
};

const state = {
  categories: [],
  cells: [],
  meta: null,
  enabled: new Set(),
  selection: null,
  chartType: "doughnut",
  chunkCache: new Map(),
  poiCache: new Map(),
  requestSeq: 0,
  renderSeq: 0,
  chart: null,
  markerLayer: null,
  isoLayer: null,
  busLayer: null,
  routeLayer: null,
  renabapLayer: null,
  busStopsEnabled: false,
  renabapEnabled: false,
  renabapPromise: null,
  busStopsPromise: null,
  lineIndexPromise: null,
  routesPromise: null,
  selectedLine: null,
  originMarker: null,
};

const map = L.map("map", { zoomControl: true }).setView(MAP_CENTER, MAP_ZOOM);

L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 19,
  attribution:
    '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> · ' +
    'POIs: <a href="https://data.buenosaires.gob.ar/">Buenos Aires Data</a> · ' +
    'Colectivos: <a href="https://datos.gob.ar/dataset/recorridos-de-servicios-de-colectivos-amba">Secretaría de Transporte</a>',
}).addTo(map);

state.isoLayer = L.layerGroup().addTo(map);
state.markerLayer = L.markerClusterGroup({
  showCoverageOnHover: false,
  maxClusterRadius: 48,
  spiderfyOnMaxZoom: true,
}).addTo(map);
state.busLayer = L.markerClusterGroup({
  showCoverageOnHover: false,
  maxClusterRadius: 38,
  spiderfyOnMaxZoom: true,
  spiderfyDistanceMultiplier: 2,
  spiderLegPolylineOptions: {
    weight: 1.5,
    color: "#6a1b9a",
    opacity: 0.5,
    interactive: false,
  },
  iconCreateFunction: (cluster) =>
    L.divIcon({
      className: "bus-cluster-icon",
      html: `<div class="bus-cluster"><span>${cluster.getChildCount()}</span></div>`,
      iconSize: [30, 30],
    }),
}).addTo(map);
state.routeLayer = L.layerGroup().addTo(map);

// Los barrios van debajo de los recorridos y los marcadores.
map.createPane("renabapPane");
map.getPane("renabapPane").style.zIndex = 390;
state.renabapLayer = L.layerGroup().addTo(map);

const sidebarEl = document.getElementById("sidebar");
const statusEl = document.getElementById("status");
const layersEl = document.getElementById("layers");
const summaryEl = document.getElementById("summary");
const chartCanvas = document.getElementById("chart");
const chartEmptyEl = document.getElementById("chart-empty");
const toggleSidebarEl = document.getElementById("toggle-sidebar");
const closeSidebarEl = document.getElementById("close-sidebar");
const toggleBusStopsEl = document.getElementById("toggle-bus-stops");
const busInfoEl = document.getElementById("bus-info");
const toggleRenabapEl = document.getElementById("toggle-renabap");
const renabapInfoEl = document.getElementById("renabap-info");
const lineInputEl = document.getElementById("line-input");
const lineOptionsEl = document.getElementById("line-options");
const showLineEl = document.getElementById("show-line");
const clearLineEl = document.getElementById("clear-line");
const dataUpdatedEl = document.getElementById("data-updated");

const originIcon = L.divIcon({
  className: "origin-icon",
  html: "<span></span>",
  iconSize: [18, 18],
  iconAnchor: [9, 9],
});

/** Actualiza el mensaje de estado del panel. */
function setStatus(message, kind = "") {
  statusEl.textContent = message;
  statusEl.className = `status${kind ? ` ${kind}` : ""}`;
}

/** Da formato argentino (dd/mm/aaaa) a la fecha de generación del export. */
function formatUpdatedDate(isoString) {
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return "";
  return new Intl.DateTimeFormat("es-AR", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    timeZone: "America/Argentina/Buenos_Aires",
  }).format(date);
}

/** Muestra en el pie la fecha de la última actualización de los datos. */
function renderUpdatedDate(generatedAt) {
  const formatted = formatUpdatedDate(generatedAt);
  if (!formatted) return;
  dataUpdatedEl.textContent = `Datos actualizados al ${formatted}.`;
  dataUpdatedEl.title = `Export generado: ${generatedAt}`;
  dataUpdatedEl.hidden = false;
}

/** Escapa texto para insertarlo en HTML de popups. */
function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (character) => {
    const entities = {
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#39;",
    };
    return entities[character];
  });
}

/** Descarga y parsea un JSON, con un error legible si falla. */
async function fetchJson(url) {
  const response = await fetch(url);
  if (!response.ok) {
    throw new Error(`No se pudo cargar ${url} (HTTP ${response.status})`);
  }
  return response.json();
}

/** Devuelve la metadata de una categoría por su key. */
function categoryByKey(key) {
  return state.categories.find((category) => category.key === key);
}

/** Devuelve el chunk de isocronas, cacheando la promesa para evitar duplicados. */
function getChunk(chunkId) {
  if (!state.chunkCache.has(chunkId)) {
    const promise = fetchJson(`${CHUNKS_DIR}/iso_${chunkId}.json`).catch((error) => {
      state.chunkCache.delete(chunkId);
      throw error;
    });
    state.chunkCache.set(chunkId, promise);
  }
  return state.chunkCache.get(chunkId);
}

/** Devuelve los POIs de una categoría, con carga diferida y cacheada. */
function getPois(key) {
  if (!state.poiCache.has(key)) {
    const promise = fetchJson(`${POIS_DIR}/${key}.json`)
      .then((data) => data.features)
      .catch((error) => {
        state.poiCache.delete(key);
        throw error;
      });
    state.poiCache.set(key, promise);
  }
  return state.poiCache.get(key);
}

/** Devuelve las paradas lógicas de colectivo, cacheando la promesa. */
function getBusStops() {
  if (!state.busStopsPromise) {
    state.busStopsPromise = fetchJson(`${COLECTIVOS_DIR}/paradas.json`)
      .then((data) => data.paradas || [])
      .catch((error) => {
        state.busStopsPromise = null;
        throw error;
      });
  }
  return state.busStopsPromise;
}

/** Devuelve el índice de líneas con sus recorridos (para el autocompletado). */
function getLineIndex() {
  if (!state.lineIndexPromise) {
    state.lineIndexPromise = fetchJson(`${COLECTIVOS_DIR}/index.json`)
      .then((data) => data.lineas || {})
      .catch((error) => {
        state.lineIndexPromise = null;
        throw error;
      });
  }
  return state.lineIndexPromise;
}

/** Devuelve los trazados de todas las líneas (carga diferida). */
function getRoutes() {
  if (!state.routesPromise) {
    state.routesPromise = fetchJson(`${COLECTIVOS_DIR}/lineas.json`)
      .then((data) => data.features || [])
      .catch((error) => {
        state.routesPromise = null;
        throw error;
      });
  }
  return state.routesPromise;
}

/** Normaliza el número de línea escrito por el usuario. */
function normalizeLineInput(value) {
  const text = String(value ?? "").trim();
  if (!text) return "";
  if (/^\d+$/.test(text)) return String(Number(text));
  return text.toUpperCase();
}

/** Actualiza el mensaje de la sección de colectivos. */
function setBusInfo(message) {
  busInfoEl.textContent = message;
}

/** Crea una parada lógica; el punto es chico pero el área clickeable es amplia. */
function busStopIcon(lineCount) {
  const dot = lineCount >= 5 ? 14 : lineCount >= 2 ? 12 : 10;
  const hit = 24;
  const color = lineCount >= 5 ? "#4a148c" : lineCount >= 2 ? "#6a1b9a" : "#9575cd";
  return L.divIcon({
    className: "bus-stop-icon",
    html:
      '<span class="bus-stop-hit">' +
      `<span class="bus-stop-dot" style="width:${dot}px;height:${dot}px;` +
      `background:${color}"></span></span>`,
    iconSize: [hit, hit],
    iconAnchor: [hit / 2, hit / 2],
    popupAnchor: [0, -dot / 2],
  });
}

/** Traduce el código compacto de sentidos a texto legible. */
function sentidoText(code) {
  if (code === "IV") return "ida y vuelta";
  if (code === "I") return "ida";
  if (code === "V") return "vuelta";
  return "";
}

/** Arma el HTML del popup de una parada lógica. */
function busPopupHtml(nombre, lineas, coordinates, origin) {
  const title = nombre ? escapeHtml(nombre) : "Parada de colectivo";
  const rows = [`<strong>🚌 ${title}</strong>`];
  const distance = formatDistance(origin, coordinates);
  if (distance) {
    rows.push(`<span class="popup-distance">${distance}</span>`);
  }
  const detail = lineas
    .map(([linea, code]) => {
      const sentido = sentidoText(code);
      return `Línea ${escapeHtml(linea)}${sentido ? ` · ${sentido}` : ""}`;
    })
    .join("<br>");
  if (detail) {
    rows.push(detail);
  }
  rows.push('<span class="popup-source">Fuente: Buenos Aires Data</span>');
  return rows.join("<br>");
}

/** Dibuja las paradas lógicas que caen dentro de la isocrona seleccionada. */
async function renderBusStops() {
  const selection = state.selection;
  if (!selection) {
    state.busLayer.clearLayers();
    return 0;
  }
  if (!state.busStopsEnabled) {
    state.busLayer.clearLayers();
    return 0;
  }

  let stops;
  try {
    stops = await getBusStops();
  } catch (error) {
    setBusInfo(`No se pudieron cargar las paradas: ${error.message}`);
    return 0;
  }
  if (state.selection !== selection || !state.busStopsEnabled) return 0;

  const polygon = selection.entry.geometry;
  const [minLon, minLat, maxLon, maxLat] = turf.bbox(polygon);
  state.busLayer.clearLayers();
  let shown = 0;
  for (const [lat, lon, nombre, lineas] of stops) {
    if (lat < minLat || lat > maxLat || lon < minLon || lon > maxLon) continue;
    if (!turf.booleanPointInPolygon(turf.point([lon, lat]), polygon)) continue;
    const marker = L.marker([lat, lon], {
      icon: busStopIcon(lineas.length),
      bubblingMouseEvents: false,
    });
    marker.bindPopup(() => busPopupHtml(nombre, lineas, [lon, lat], selection.clicked));
    state.busLayer.addLayer(marker);
    shown += 1;
  }
  setBusInfo(
    `${shown} paradas dentro de la isocrona (una por lugar, con ida y vuelta juntas).`,
  );
  return shown;
}

/** Actualiza el mensaje de la sección de barrios populares. */
function setRenabapInfo(message) {
  renabapInfoEl.textContent = message;
}

/** Descarga los barrios populares una sola vez y cachea la promesa. */
function getRenabap() {
  if (!state.renabapPromise) {
    state.renabapPromise = fetchJson(RENABAP_URL)
      .then((data) => data.features || [])
      .catch((error) => {
        state.renabapPromise = null;
        throw error;
      });
  }
  return state.renabapPromise;
}

/** Arma el HTML del popup de un barrio popular. */
function renabapPopupHtml(properties) {
  const rows = [`<strong>${escapeHtml(properties.nombre || "Barrio popular")}</strong>`];
  const place = [properties.comuna, properties.localidad]
    .filter(Boolean)
    .map(escapeHtml)
    .join(" · ");
  if (place) {
    rows.push(`<span class="popup-cat">${place}</span>`);
  }
  const familias = Number(properties.familias);
  if (Number.isFinite(familias) && familias > 0) {
    rows.push(`${familias.toLocaleString("es-AR")} familias aprox.`);
  }
  rows.push('<span class="popup-source">Fuente: ReNaBaP (SISU)</span>');
  return rows.join("<br>");
}

/** Muestra u oculta la capa de barrios populares del ReNaBaP. */
async function renderRenabap() {
  if (!state.renabapEnabled) {
    state.renabapLayer.clearLayers();
    setRenabapInfo(DEFAULT_RENABAP_INFO);
    return;
  }

  setRenabapInfo("Cargando barrios populares...");
  let features;
  try {
    features = await getRenabap();
  } catch (error) {
    if (state.renabapEnabled) {
      setRenabapInfo(`No se pudieron cargar los barrios: ${error.message}`);
    }
    return;
  }
  if (!state.renabapEnabled) return;

  state.renabapLayer.clearLayers();
  if (!features.length) {
    setRenabapInfo("No hay barrios populares para mostrar.");
    return;
  }

  const layer = L.geoJSON(
    { type: "FeatureCollection", features },
    {
      pane: "renabapPane",
      bubblingMouseEvents: false,
      style: {
        color: "#b71c1c",
        weight: 1.5,
        opacity: 0.9,
        fillColor: "#e53935",
        fillOpacity: 0.12,
      },
      onEachFeature: (feature, featureLayer) => {
        featureLayer.options.bubblingMouseEvents = false;
        featureLayer.bindPopup(() => renabapPopupHtml(feature.properties));
      },
    },
  );
  state.renabapLayer.addLayer(layer);
  setRenabapInfo(`${features.length} barrios populares del ReNaBaP en CABA.`);
}

/** Completa el datalist con las líneas disponibles. */
function fillLineOptions(index) {
  const fragment = document.createDocumentFragment();
  Object.keys(index).forEach((linea) => {
    const option = document.createElement("option");
    option.value = linea;
    fragment.append(option);
  });
  lineOptionsEl.replaceChildren(fragment);
}

/** Dibuja el recorrido de una línea elegida (ida sólida, vuelta punteada). */
async function showLine(rawValue) {
  const linea = normalizeLineInput(rawValue);
  if (!linea) {
    setBusInfo("Escribí un número de línea (por ejemplo 12).");
    return;
  }

  const index = await getLineIndex().catch(() => null);
  if (index && !index[linea]) {
    setBusInfo(`No hay recorrido oficial para la línea ${linea}.`);
    return;
  }

  setBusInfo(`Cargando recorrido de la línea ${linea}...`);
  let routes;
  try {
    routes = await getRoutes();
  } catch (error) {
    setBusInfo(`No se pudo cargar la línea ${linea}: ${error.message}`);
    return;
  }

  state.routeLayer.clearLayers();
  const features = routes.filter((feature) => feature.properties?.linea === linea);
  if (!features.length) {
    clearLineEl.hidden = true;
    setBusInfo(`No hay recorrido oficial para la línea ${linea}.`);
    return;
  }

  const recorridos = [
    ...new Set(features.map((feature) => feature.properties.recorrido).filter(Boolean)),
  ].sort();
  const bounds = L.latLngBounds();
  features.forEach((feature) => {
    const isVuelta = feature.properties.sentido === "Vuelta";
    const empresa = feature.properties.empresa || "";
    const librea = feature.properties.librea || "";
    const banda = feature.properties.banda;
    if (banda) {
      // Contorno detrás del trazo principal para aproximar libreas de dos tonos.
      L.geoJSON(feature, {
        style: {
          color: banda,
          weight: isVuelta ? 6 : 7,
          opacity: isVuelta ? 0.5 : 0.9,
          dashArray: isVuelta ? "6 6" : null,
        },
        interactive: false,
      }).addTo(state.routeLayer);
    }
    const layer = L.geoJSON(feature, {
      style: {
        color: feature.properties.color || BUS_COLOR,
        weight: isVuelta ? 3 : 4,
        opacity: isVuelta ? 0.55 : 0.85,
        dashArray: isVuelta ? "6 6" : null,
      },
    });
    layer.bindTooltip(
      `Línea ${escapeHtml(linea)}${empresa ? ` · ${escapeHtml(empresa)}` : ""} · ` +
        `Recorrido ${escapeHtml(feature.properties.recorrido || "")} · ` +
        `${isVuelta ? "Vuelta" : "Ida"}${librea ? ` · Librea: ${escapeHtml(librea)}` : ""}`,
      { sticky: true },
    );
    layer.addTo(state.routeLayer);
    bounds.extend(layer.getBounds());
  });

  state.selectedLine = linea;
  clearLineEl.hidden = false;
  if (bounds.isValid()) {
    map.fitBounds(bounds, { padding: [30, 30], maxZoom: 14 });
  }
  const empresas = [
    ...new Set(features.map((feature) => feature.properties.empresa).filter(Boolean)),
  ];
  const empresaText = empresas.length ? ` (${empresas.join(", ")})` : "";
  const recorridosText = recorridos.length ? `recorrido ${recorridos.join(", ")} · ` : "";
  setBusInfo(
    `Línea ${linea}${empresaText}: ${recorridosText}${features.length} trazados ` +
      "(ida sólida, vuelta punteada; color de librea aproximado).",
  );
}

/** Quita el recorrido de línea dibujado. */
function clearLine() {
  state.routeLayer.clearLayers();
  state.selectedLine = null;
  clearLineEl.hidden = true;
  lineInputEl.value = "";
  setBusInfo(DEFAULT_BUS_INFO);
}

/** Busca la celda precomputada más cercana a un punto geográfico. */
function nearestCell(lat, lon) {
  const cosLat = Math.cos((lat * Math.PI) / 180);
  let best = null;
  let bestSq = Infinity;
  for (const cell of state.cells) {
    const dx = (cell.lon - lon) * cosLat;
    const dy = cell.lat - lat;
    const distanceSq = dx * dx + dy * dy;
    if (distanceSq < bestSq) {
      bestSq = distanceSq;
      best = cell;
    }
  }
  return { cell: best, distanceM: Math.sqrt(bestSq) * 111320 };
}

/** Crea el icono emoji de una categoría para el mapa. */
function poiIcon(category) {
  return L.divIcon({
    className: "poi-icon",
    html: `<span style="background:${category.color}">${category.icono}</span>`,
    iconSize: [26, 26],
    iconAnchor: [13, 13],
    popupAnchor: [0, -13],
  });
}

/** Calcula la distancia en metros entre el origen y un POI. */
function distanceMeters(origin, coordinates) {
  return turf.distance([origin.lng, origin.lat], coordinates, { units: "meters" });
}

/** Formatea la distancia al punto elegido en metros y cuadras aproximadas. */
function formatDistance(origin, coordinates) {
  if (!origin || !coordinates) return "";
  const meters = distanceMeters(origin, coordinates);
  if (!Number.isFinite(meters)) return "";

  const metersText =
    meters >= 1000
      ? `${(meters / 1000).toLocaleString("es-AR", { maximumFractionDigits: 1 })} km`
      : `${Math.round(meters / 10) * 10} m`;
  const blocksValue = meters / METERS_PER_BLOCK;
  const blocks =
    blocksValue >= 10
      ? Math.round(blocksValue).toLocaleString("es-AR")
      : blocksValue.toLocaleString("es-AR", { maximumFractionDigits: 1 });
  return `a ~${metersText} · ${blocks} cuadras en línea recta`;
}

/** Arma el HTML del popup de un POI. */
function popupHtml(category, feature, origin) {
  const properties = feature.properties;
  const name = typeof properties?.nombre === "string" && properties.nombre.trim();
  const title = name ? escapeHtml(properties.nombre) : escapeHtml(category.etiqueta);
  const lines = [`<strong>${category.icono} ${title}</strong>`];
  lines.push(`<span class="popup-cat">${escapeHtml(category.etiqueta)}</span>`);

  const distance = formatDistance(origin, feature.geometry.coordinates);
  if (distance) {
    lines.push(`<span class="popup-distance">${distance}</span>`);
  }

  if (properties?.props?.fuente === "gcba") {
    lines.push('<span class="popup-source">Fuente: Buenos Aires Data</span>');
  }

  const lineas = properties?.props?.lineas;
  if (Array.isArray(lineas) && lineas.length) {
    const detail = lineas
      .map((item) => {
        const sentido = item.sentido ? ` &middot; ${escapeHtml(item.sentido)}` : "";
        return `Línea ${escapeHtml(item.linea)}${sentido}`;
      })
      .join("<br>");
    lines.push(detail);
  }
  return lines.join("<br>");
}

/** Mueve (o crea) el marcador del punto elegido. */
function setOrigin(latlng) {
  if (state.originMarker) {
    state.originMarker.setLatLng(latlng);
  } else {
    state.originMarker = L.marker(latlng, { icon: originIcon }).addTo(map);
  }
}

/** Dibuja el polígono de la isocrona de 15 minutos. */
function drawIsochrone(geometry) {
  state.isoLayer.clearLayers();
  // No interactiva: el clic debe llegar al mapa o a la capa de barrios.
  const layer = L.geoJSON(geometry, { style: ISO_STYLE, interactive: false });
  layer.addTo(state.isoLayer);

  const bounds = layer.getBounds();
  if (bounds.isValid()) {
    map.fitBounds(bounds, { padding: [40, 40], maxZoom: 15 });
  }
}

/** Construye la lista de categorías con sus checkboxes. */
function buildCategories(categories) {
  state.categories = categories;
  state.enabled = new Set(categories.map((category) => category.key));

  const fragment = document.createDocumentFragment();
  categories.forEach((category) => {
    const input = document.createElement("input");
    input.type = "checkbox";
    input.checked = true;
    input.dataset.key = category.key;
    input.addEventListener("change", () => {
      if (input.checked) {
        state.enabled.add(category.key);
      } else {
        state.enabled.delete(category.key);
      }
      refreshSelection();
    });

    const icon = document.createElement("span");
    icon.className = "icon";
    icon.textContent = category.icono;

    const labelText = document.createElement("span");
    labelText.className = "layer-label";
    labelText.textContent = category.etiqueta;

    const count = document.createElement("span");
    count.className = "layer-count";
    count.dataset.key = category.key;
    count.textContent = "—";

    const label = document.createElement("label");
    label.append(input, icon, labelText, count);

    const item = document.createElement("li");
    item.append(label);
    fragment.append(item);
  });
  layersEl.replaceChildren(fragment);
}

/** Muestra u oculta todas las categorías. */
function setAllCategories(checked) {
  state.enabled = checked
    ? new Set(state.categories.map((category) => category.key))
    : new Set();
  layersEl.querySelectorAll("input[data-key]").forEach((input) => {
    input.checked = checked;
  });
  refreshSelection();
}

/** Actualiza los conteos por categoría en la lista de filtros. */
function updateLayerCounts(counts) {
  layersEl.querySelectorAll(".layer-count").forEach((element) => {
    element.textContent = counts[element.dataset.key] || 0;
  });
}

/** Renderiza la tabla de proporciones por categoría. */
function renderSummary(categories, counts, total) {
  summaryEl.replaceChildren();
  categories.forEach((category) => {
    const count = counts[category.key] || 0;
    const percentage = total ? Math.round((count / total) * 100) : 0;

    const dot = document.createElement("span");
    dot.className = "dot";
    dot.style.background = category.color;

    const icon = document.createElement("span");
    icon.className = "sum-icon";
    icon.textContent = category.icono;

    const label = document.createElement("span");
    label.className = "sum-label";
    label.textContent = category.etiqueta;

    const countEl = document.createElement("span");
    countEl.className = "sum-count";
    countEl.textContent = count;

    const pctEl = document.createElement("span");
    pctEl.className = "sum-pct";
    pctEl.textContent = `${percentage}%`;

    const item = document.createElement("li");
    item.append(dot, icon, label, countEl, pctEl);
    summaryEl.append(item);
  });
}

/** Muestra un mensaje en lugar del gráfico. */
function showChartEmpty(message) {
  if (state.chart) {
    state.chart.destroy();
    state.chart = null;
  }
  chartCanvas.hidden = true;
  chartEmptyEl.hidden = false;
  chartEmptyEl.textContent = message;
}

/** Dibuja la torta o el gráfico de barras con Chart.js. */
function renderChart(categories, counts, total) {
  if (typeof Chart === "undefined") {
    showChartEmpty("No se pudo cargar el gráfico (Chart.js).");
    return;
  }
  if (!categories.length) {
    showChartEmpty("Elegí al menos una categoría para ver la composición.");
    return;
  }
  if (!total) {
    showChartEmpty("No hay servicios de las categorías elegidas en esta isocrona.");
    return;
  }

  if (state.chart) {
    state.chart.destroy();
    state.chart = null;
  }
  chartCanvas.hidden = false;
  chartEmptyEl.hidden = true;

  const isBar = state.chartType === "bar";
  const values = categories.map((category) => counts[category.key] || 0);
  const options = {
    responsive: true,
    maintainAspectRatio: false,
    animation: { duration: 250 },
    plugins: {
      legend: { display: false },
      tooltip: {
        callbacks: {
          label: (context) => {
            const value = context.parsed?.x ?? context.parsed?.y ?? context.raw;
            const percentage = total ? Math.round((value / total) * 100) : 0;
            return ` ${value} (${percentage}%)`;
          },
        },
      },
    },
  };
  if (isBar) {
    options.indexAxis = "y";
    options.scales = {
      x: { beginAtZero: true, ticks: { precision: 0 }, grid: { color: "#eef2f0" } },
      y: { grid: { display: false } },
    };
  }

  state.chart = new Chart(chartCanvas, {
    type: state.chartType,
    data: {
      labels: categories.map((category) => category.etiqueta),
      datasets: [
        {
          data: values,
          backgroundColor: categories.map((category) => category.color),
          borderColor: "#ffffff",
          borderWidth: isBar ? 0 : 1,
          borderRadius: isBar ? 6 : 0,
        },
      ],
    },
    options,
  });
}

/** Refresca gráfico, tabla y conteos con los datos de la selección actual. */
function updateCountsUI(counts) {
  const enabled = state.categories.filter((category) => state.enabled.has(category.key));
  const total = enabled.reduce((sum, category) => sum + (counts[category.key] || 0), 0);
  updateLayerCounts(counts);
  renderSummary(enabled, counts, total);
  renderChart(enabled, counts, total);
}

/** Vuelve a dibujar POIs y gráfico cuando cambian los filtros. */
async function refreshSelection() {
  if (!state.selection) return;
  try {
    await renderSelection();
  } catch (error) {
    setStatus(`No se pudieron cargar los servicios: ${error.message}`, "error");
  }
}

/** Carga los POIs tildados, los filtra dentro del polígono y los dibuja. */
async function renderSelection() {
  const selection = state.selection;
  if (!selection) return;

  const renderSeq = ++state.renderSeq;
  const { entry } = selection;
  const enabled = state.categories.filter((category) => state.enabled.has(category.key));

  if (!enabled.length) {
    state.markerLayer.clearLayers();
    updateCountsUI(entry.counts);
    if (state.busStopsEnabled) {
      await renderBusStops();
      setStatus("Sin categorías de servicios: se muestran solo paradas de colectivo.", "ok");
    } else {
      setStatus("Elegí al menos una categoría para ver servicios en el mapa.", "error");
    }
    return;
  }

  const polygon = entry.geometry;
  const results = await Promise.all(
    enabled.map(async (category) => {
      const features = await getPois(category.key);
      const inside = features.filter((feature) =>
        turf.booleanPointInPolygon(turf.point(feature.geometry.coordinates), polygon),
      );
      return { category, inside };
    }),
  );

  if (renderSeq !== state.renderSeq || state.selection !== selection) return;

  state.markerLayer.clearLayers();
  let markerCount = 0;
  // Con la capa de paradas activa, sus marcadores ya muestran cada parada.
  const hideBusStopPois = state.busStopsEnabled;
  results.forEach(({ category, inside }) => {
    inside.forEach((feature) => {
      if (hideBusStopPois && feature.properties?.props?.parada_colectivo) return;
      const [lon, lat] = feature.geometry.coordinates;
      const marker = L.marker([lat, lon], { icon: poiIcon(category) });
      const origin = selection.clicked;
      // El contenido se arma recién al abrir el popup: no agrega trabajo al render.
      marker.bindPopup(() => popupHtml(category, feature, origin));
      state.markerLayer.addLayer(marker);
      markerCount += 1;
    });
  });

  updateCountsUI(entry.counts);
  const busStops = await renderBusStops();
  const stopsText = busStops ? ` y ${busStops} paradas` : "";
  setStatus(`Isocrona lista: ${markerCount} servicios${stopsText} a 15 minutos.`, "ok");
}

/** Indica si el clic cayó sobre un marcador, popup o control del mapa. */
function clickedOnOverlay(event) {
  const target = event.originalEvent?.target;
  return Boolean(
    target instanceof Element &&
      target.closest(".leaflet-marker-icon, .leaflet-popup, .leaflet-control"),
  );
}

/** Maneja el clic en el mapa: busca la celda y muestra su isocrona. */
async function handleMapClick(event) {
  if (clickedOnOverlay(event)) return;
  const requestSeq = ++state.requestSeq;
  const { cell, distanceM } = nearestCell(event.latlng.lat, event.latlng.lng);

  if (!cell || distanceM > MAX_SNAP_M) {
    setStatus("Ese punto queda fuera de la cobertura de CABA.", "error");
    return;
  }

  setOrigin(event.latlng);
  sidebarEl.classList.remove("open");
  setStatus("Calculando isocrona de 15 minutos...", "loading");

  try {
    const chunk = await getChunk(cell.chunk);
    if (requestSeq !== state.requestSeq) return;

    const entry = chunk.cells.find((candidate) => candidate.i === cell.index);
    if (!entry) {
      throw new Error("No se encontró la isocrona para esa celda.");
    }

    state.selection = { cell, entry, clicked: event.latlng };
    drawIsochrone(entry.geometry);
    await renderSelection();
  } catch (error) {
    if (requestSeq !== state.requestSeq) return;
    setStatus(`No se pudo calcular la isocrona: ${error.message}`, "error");
  }
}

/** Conecta botones y gestos de la interfaz. */
function bindEvents() {
  document.getElementById("select-all").addEventListener("click", () => {
    setAllCategories(true);
  });
  document.getElementById("select-none").addEventListener("click", () => {
    setAllCategories(false);
  });

  document.querySelectorAll("[data-chart]").forEach((button) => {
    button.addEventListener("click", () => {
      state.chartType = button.dataset.chart;
      document.querySelectorAll("[data-chart]").forEach((other) => {
        other.classList.toggle("active", other === button);
      });
      if (state.selection) {
        updateCountsUI(state.selection.entry.counts);
      }
    });
  });

  toggleSidebarEl.addEventListener("click", () => {
    sidebarEl.classList.add("open");
  });
  closeSidebarEl.addEventListener("click", () => {
    sidebarEl.classList.remove("open");
  });

  toggleRenabapEl.addEventListener("change", () => {
    state.renabapEnabled = toggleRenabapEl.checked;
    renderRenabap();
  });

  toggleBusStopsEl.addEventListener("change", () => {
    state.busStopsEnabled = toggleBusStopsEl.checked;
    if (!state.busStopsEnabled) {
      state.busLayer.clearLayers();
      setBusInfo(DEFAULT_BUS_INFO);
      if (state.selection) refreshSelection();
      return;
    }
    if (!state.selection) {
      setBusInfo("Hacé clic en el mapa para ver las paradas a 15 minutos.");
      return;
    }
    refreshSelection();
  });

  showLineEl.addEventListener("click", () => {
    showLine(lineInputEl.value);
  });
  lineInputEl.addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
      event.preventDefault();
      showLine(lineInputEl.value);
    }
  });
  clearLineEl.addEventListener("click", clearLine);
}

/** Carga datos iniciales y prepara el mapa. */
async function init() {
  try {
    const [categories, grid] = await Promise.all([
      fetchJson(CATEGORIES_URL),
      fetchJson(GRID_URL),
    ]);

    state.meta = grid;
    state.cells = grid.cells.map(([lat, lon, chunk], index) => ({
      lat,
      lon,
      chunk,
      index,
    }));
    renderUpdatedDate(grid.generado);

    buildCategories(categories);
    bindEvents();
    map.on("click", handleMapClick);

    // La capa de colectivos es opcional: si no existe, la app sigue funcionando.
    getLineIndex()
      .then(fillLineOptions)
      .catch(() => {});

    const total = grid.cells_total.toLocaleString("es-AR");
    setStatus(`Datos listos (${total} celdas). Hacé clic en el mapa.`, "ok");
  } catch (error) {
    setStatus(`No se pudieron cargar los datos: ${error.message}`, "error");
  }
}

init();
