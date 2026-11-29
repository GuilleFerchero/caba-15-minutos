/**
 * Mapa interactivo de isocronas caminables de CABA.
 * Un clic consulta la API y dibuja isocronas y POIs.
 */

const API_URL = "/api/v1/isochrones";
const CATEGORIES = [
  { key: "hospitales", label: "Hospitales", color: "#d32f2f" },
  { key: "escuelas", label: "Escuelas", color: "#1976d2" },
  { key: "transporte", label: "Subte / Tren", color: "#6a1b9a" },
  { key: "espacios_verdes", label: "Espacios verdes", color: "#2e7d32" },
];
const ISO_COLORS = { 5: "#2e7d32", 10: "#f9a825", 15: "#c62828" };

const map = L.map("map").setView([-34.6037, -58.3816], 12);

L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 19,
  attribution: "&copy; colaboradores de OpenStreetMap",
}).addTo(map);

const statusEl = document.getElementById("status");
const resultsEl = document.getElementById("results");

const isoGroup = L.layerGroup().addTo(map);
const poiGroups = {};
CATEGORIES.forEach(({ key }) => {
  poiGroups[key] = L.layerGroup().addTo(map);
});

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

/** Consulta la API para el punto elegido. */
async function requestIsochrones(latlng) {
  const params = new URLSearchParams({
    lat: latlng.lat.toFixed(6),
    lon: latlng.lng.toFixed(6),
    minutes: "5,10,15",
  });
  const response = await fetch(`${API_URL}?${params.toString()}`);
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

/** Dibuja los POIs por categoría y devuelve el total. */
function drawPois(pois) {
  let total = 0;
  CATEGORIES.forEach(({ key, label, color }) => {
    const items = pois?.[key] || [];
    items.forEach((poi) => {
      const marker = L.circleMarker([poi.lat, poi.lon], {
        radius: 5,
        color,
        fillColor: color,
        fillOpacity: 0.85,
        weight: 1,
      });
      const minutes = poi.props?.minutos;
      const detail = minutes ? `${label} · a ${minutes} min` : label;
      marker.bindPopup(`<strong>${poi.nombre || label}</strong><br>${detail}`);
      marker.addTo(poiGroups[key]);
    });
    total += items.length;
  });
  return total;
}

/** Muestra el conteo de POIs por categoría. */
function renderSummary(payload) {
  resultsEl.textContent = CATEGORIES.map(
    ({ key, label }) => `${label}: ${(payload.pois?.[key] || []).length}`,
  ).join(" · ");
}

/** Maneja el clic en el mapa: calcula y renderiza el resultado. */
async function handleMapClick(event) {
  setOrigin(event.latlng);
  setStatus("Calculando isocronas...");
  clearResults();
  try {
    const payload = await requestIsochrones(event.latlng);
    drawIsochrones(payload.isochrones);
    const total = drawPois(payload.pois);
    renderSummary(payload);
    setStatus(`Listo: ${total} puntos de interés alcanzables.`);
  } catch (error) {
    setStatus(`No se pudo calcular: ${error.message}`, true);
  }
}

map.on("click", handleMapClick);

document.querySelectorAll("[data-category]").forEach((input) => {
  input.addEventListener("change", () => {
    const group = poiGroups[input.dataset.category];
    if (!group) return;
    if (input.checked) {
      group.addTo(map);
    } else {
      map.removeLayer(group);
    }
  });
});
