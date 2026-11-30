/**
 * Mapa interactivo de isocronas caminables de CABA.
 * Un clic consulta la API y dibuja isocronas y POIs de las categorías tildadas.
 */

const ISO_API_URL = "/api/v1/isochrones";
const CATEGORIES_API_URL = "/api/v1/categorias";
const DEFAULT_CHECKED = new Set(["salud", "educacion", "espacios_verdes"]);
const ISO_COLORS = { 5: "#2e7d32", 10: "#f9a825", 15: "#c62828" };

const map = L.map("map").setView([-34.6037, -58.3816], 12);

L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 19,
  attribution: "&copy; colaboradores de OpenStreetMap",
}).addTo(map);

const statusEl = document.getElementById("status");
const resultsEl = document.getElementById("results");
const layersEl = document.getElementById("layers");

const isoGroup = L.layerGroup().addTo(map);
const poiGroups = {};
let categories = [];
let originMarker = null;

/** Actualiza el mensaje de estado del panel. */
function setStatus(message, isError = false) {
  statusEl.textContent = message;
  statusEl.classList.toggle("error", isError);
}

/** Limpia isocronas, POIs y resumen de la consulta anterior. */
function clearResults() {
  isoGroup.clearLayers();
  Object.values(poiGroups).forEach((group) => group.clearLayers());
  resultsEl.textContent = "";
}

/** Mueve (o crea) el marcador del punto de origen. */
function setOrigin(latlng) {
  if (originMarker) {
    originMarker.setLatLng(latlng);
  } else {
    originMarker = L.marker(latlng).addTo(map);
  }
}

/** Crea el ícono emoji de una categoría para el mapa. */
function categoryIcon(category) {
  return L.divIcon({
    className: "poi-icon",
    html: `<span style="background:${category.color}">${category.icono}</span>`,
    iconSize: [26, 26],
    iconAnchor: [13, 13],
    popupAnchor: [0, -13],
  });
}

/** Construye los checkboxes y los grupos de capas a partir de las categorías. */
function buildCategories(list) {
  categories = list;
  list.forEach((category) => {
    const group = L.markerClusterGroup({
      showCoverageOnHover: false,
      maxClusterRadius: 50,
    });
    poiGroups[category.key] = group;

    const input = document.createElement("input");
    input.type = "checkbox";
    input.dataset.category = category.key;
    input.checked = DEFAULT_CHECKED.has(category.key);
    input.addEventListener("change", () => toggleCategory(category.key, input.checked));

    const icon = document.createElement("span");
    icon.className = "icon";
    icon.textContent = category.icono;

    const label = document.createElement("label");
    label.append(input, icon, document.createTextNode(category.etiqueta));

    const item = document.createElement("li");
    item.append(label);
    layersEl.append(item);

    if (input.checked) {
      group.addTo(map);
    }
  });
}

/** Muestra u oculta la capa de una categoría ya cargada. */
function toggleCategory(key, checked) {
  const group = poiGroups[key];
  if (!group) return;
  if (checked) {
    group.addTo(map);
  } else {
    map.removeLayer(group);
  }
}

/** Devuelve las keys de las categorías tildadas. */
function selectedCategories() {
  return [...layersEl.querySelectorAll("input[data-category]:checked")].map(
    (input) => input.dataset.category,
  );
}

/** Consulta la API para el punto y las categorías elegidas. */
async function requestIsochrones(latlng, keys) {
  const params = new URLSearchParams({
    lat: latlng.lat.toFixed(6),
    lon: latlng.lng.toFixed(6),
    minutes: "5,10,15",
    categorias: keys.join(","),
  });
  const response = await fetch(`${ISO_API_URL}?${params.toString()}`);
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(payload.detail || `Error ${response.status}`);
  }
  return payload;
}

/** Dibuja los polígonos de isocronas como capas GeoJSON. */
function drawIsochrones(isochrones) {
  (isochrones || []).forEach((item) => {
    const color = ISO_COLORS[item.minutes] || "#455a64";
    const layer = L.geoJSON(item.geometry, {
      style: { color, weight: 2, fillOpacity: 0.12 },
    });
    layer.bindTooltip(`${item.minutes} minutos`, { sticky: true });
    layer.addTo(isoGroup);
  });
}

/** Arma el HTML del popup, incluyendo líneas y sentido de colectivos. */
function popupHtml(category, poi) {
  const title = `<strong>${category.icono} ${poi.nombre || category.etiqueta}</strong>`;
  const minutes = poi.props?.minutos;
  const minutesLine = minutes ? `<br><em>a ${minutes} min</em>` : "";
  const lineas = poi.props?.lineas;
  if (Array.isArray(lineas) && lineas.length) {
    const rows = lineas
      .map((item) => {
        const sentido = item.sentido ? ` · ${item.sentido}` : "";
        return `Línea ${item.linea}${sentido}`;
      })
      .join("<br>");
    return `${title}<br>${rows}${minutesLine}`;
  }
  return `${title}<br>${category.etiqueta}${minutesLine}`;
}

/** Dibuja los POIs por categoría y devuelve el total. */
function drawPois(pois) {
  let total = 0;
  categories.forEach((category) => {
    const items = pois?.[category.key] || [];
    const group = poiGroups[category.key];
    if (!group) return;
    items.forEach((poi) => {
      const marker = L.marker([poi.lat, poi.lon], { icon: categoryIcon(category) });
      marker.bindPopup(popupHtml(category, poi));
      group.addLayer(marker);
    });
    total += items.length;
  });
  return total;
}

/** Muestra el conteo de POIs por categoría consultada. */
function renderSummary(payload) {
  resultsEl.textContent = categories
    .filter((category) => payload.pois?.[category.key])
    .map(
      (category) =>
        `${category.icono} ${category.etiqueta}: ${payload.pois[category.key].length}`,
    )
    .join(" · ");
}

/** Maneja el clic en el mapa: calcula y renderiza el resultado. */
async function handleMapClick(event) {
  const keys = selectedCategories();
  if (!keys.length) {
    setStatus("Elegí al menos una categoría en el panel.", true);
    return;
  }
  setOrigin(event.latlng);
  setStatus("Calculando isocronas...");
  clearResults();
  try {
    const payload = await requestIsochrones(event.latlng, keys);
    drawIsochrones(payload.isochrones);
    const total = drawPois(payload.pois);
    renderSummary(payload);
    setStatus(`Listo: ${total} puntos de interés alcanzables.`);
  } catch (error) {
    setStatus(`No se pudo calcular: ${error.message}`, true);
  }
}

/** Tilda o destilda todas las categorías. */
function selectAll(checked) {
  layersEl.querySelectorAll("input[data-category]").forEach((input) => {
    input.checked = checked;
    toggleCategory(input.dataset.category, checked);
  });
}

/** Carga las categorías desde la API y prepara el panel. */
async function init() {
  try {
    const response = await fetch(CATEGORIES_API_URL);
    if (!response.ok) {
      throw new Error(`Error ${response.status}`);
    }
    buildCategories(await response.json());
    map.on("click", handleMapClick);
    document.getElementById("select-all").addEventListener("click", () => selectAll(true));
    document.getElementById("select-none").addEventListener("click", () => selectAll(false));
    setStatus("Listo para calcular.");
  } catch (error) {
    setStatus(`No se pudieron cargar las categorías: ${error.message}`, true);
  }
}

init();
