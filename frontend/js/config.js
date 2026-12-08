// Frontend settings. The main one is where the API lives.
// At deployment change this to e.g. "https://api.<domain>" (and the same address
// in the Content-Security-Policy line at the top of index.html and admin/index.html).
export const API_BASE = "http://localhost:8000";

// Default map view: the Tywi valley.
export const MAP_CENTRE = [51.92, -4.05];
export const MAP_ZOOM = 10;

// The site opens in English. People can choose Welsh with the Cymraeg button; that
// choice is remembered on their phone. (Achub y Tywi decision, 8 Dec 2026.)
export const DEFAULT_LANG = "en";
