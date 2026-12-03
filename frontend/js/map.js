// Leaflet + OpenStreetMap standard tiles (decision T2). OSM's tile policy
// requires visible attribution and forbids offline/bulk tile download, so only
// the tiles being viewed are loaded.
/* global L */
import { MAP_CENTRE, MAP_ZOOM } from "./config.js";

const TILE_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
const ATTRIBUTION = '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors';

function pinIcon(kind) {
  return L.divIcon({ className: `pin pin-${kind}`, html: "<span></span>", iconSize: [30, 42], iconAnchor: [15, 42] });
}

export function createMap(el, { interactive = true } = {}) {
  const map = L.map(el, { zoomControl: true, attributionControl: true, dragging: interactive, tap: interactive })
    .setView(MAP_CENTRE, MAP_ZOOM);
  L.tileLayer(TILE_URL, { maxZoom: 19, attribution: ATTRIBUTION }).addTo(map);
  return map;
}

export function addPin(map, latlng, kind = "main", { draggable = true, title = "" } = {}) {
  return L.marker(latlng, { icon: pinIcon(kind), draggable, keyboard: true, title, alt: title }).addTo(map);
}
