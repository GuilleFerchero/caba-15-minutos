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

const MAP_CENTER = [-34.6037, -58.3816];
const MAP_ZOOM = 12;
const MAX_SNAP_M = 1500;
const METERS_PER_BLOCK = 100;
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
  originMarker: null,
};

const map = L.map("map", { zoomControl: true }).setView(MAP_CENTER, MAP_ZOOM);

L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 19,
  attribution:
    '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> · ' +
    'POIs: <a href="https://data.buenosaires.gob.ar/">Buenos Aires Data</a>',
}).addTo(map);

state.isoLayer = L.layerGroup().addTo(map);
state.markerLayer = L.markerClusterGroup({
  showCoverageOnHover: false,
  maxClusterRadius: 48,
  spiderfyOnMaxZoom: true,
}).addTo(map);

const sidebarEl = document.getElementById("sidebar");
const statusEl = document.getElementById("status");
const layersEl = document.getElementById("layers");
const summaryEl = document.getElementById("summary");
const chartCanvas = document.getElementById("chart");
const chartEmptyEl = document.getElementById("chart-empty");
const toggleSidebarEl = document.getElementById("toggle-sidebar");
const closeSidebarEl = document.getElementById("close-sidebar");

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
  const layer = L.geoJSON(geometry, { style: ISO_STYLE });
  layer.bindTooltip("Isocrona de 15 minutos", { sticky: true });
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
    setStatus("Elegí al menos una categoría para ver servicios en el mapa.", "error");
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
  results.forEach(({ category, inside }) => {
    inside.forEach((feature) => {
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
  setStatus(`Isocrona lista: ${markerCount} servicios a 15 minutos.`, "ok");
}

/** Maneja el clic en el mapa: busca la celda y muestra su isocrona. */
async function handleMapClick(event) {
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

    buildCategories(categories);
    bindEvents();
    map.on("click", handleMapClick);

    const total = grid.cells_total.toLocaleString("es-AR");
    setStatus(`Datos listos (${total} celdas). Hacé clic en el mapa.`, "ok");
  } catch (error) {
    setStatus(`No se pudieron cargar los datos: ${error.message}`, "error");
  }
}

init();
