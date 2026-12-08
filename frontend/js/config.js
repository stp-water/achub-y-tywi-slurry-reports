// Frontend settings. The main one is where the API lives.
// At deployment change this to e.g. "https://api.<domain>" (and the same address
// in the Content-Security-Policy line at the top of index.html and admin/index.html).
export const API_BASE = "http://localhost:8000";

// Default map view: the Tywi valley.
export const MAP_CENTRE = [51.92, -4.05];
export const MAP_ZOOM = 10;

// Language shown to someone who has not chosen one: "en" (English) or "cy" (Welsh).
// Phones set to Welsh get Welsh either way. A choice made with the switch button is remembered.
export const DEFAULT_LANG = "en";
