/**
 * Base maps. Public tile services change their access rules (OSM's volunteer servers block
 * many app domains; CARTO now requires an API key), so the app offers several keyless
 * providers in a layer switcher and remembers the user's choice. VITE_TILE_URL adds a custom one.
 */
import * as L from 'leaflet';

const DATA_ATTRIBUTION = 'Bilbaobizi (CC BY 4.0) · Open Data Euskadi (CC BY 4.0) · Routing © openrouteservice.org';
const OSM = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors';

interface Basemap {
  name: string;
  url: string;
  options: L.TileLayerOptions;
}

const BASEMAPS: Basemap[] = [
  {
    name: 'Streets (Esri)',
    url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}',
    options: { maxZoom: 19, attribution: `Tiles &copy; Esri — Esri, HERE, Garmin, ${OSM}` },
  },
  {
    name: 'Cycling (CyclOSM)',
    url: 'https://{s}.tile-cyclosm.openstreetmap.fr/cyclosm/{z}/{x}/{y}.png',
    options: { maxZoom: 20, subdomains: 'abc', attribution: `<a href="https://www.cyclosm.org">CyclOSM</a> · ${OSM}` },
  },
  {
    name: 'Humanitarian (OSM France)',
    url: 'https://{s}.tile.openstreetmap.fr/hot/{z}/{x}/{y}.png',
    options: { maxZoom: 19, subdomains: 'abc', attribution: `${OSM} · Tiles: Humanitarian OSM Team / OSM France` },
  },
  {
    name: 'OpenStreetMap',
    url: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
    options: { maxZoom: 19, attribution: OSM },
  },
];

const STORAGE_KEY = 'urbanpulse.basemap';

function savedChoice(): string | null {
  try {
    return localStorage.getItem(STORAGE_KEY);
  } catch {
    return null;
  }
}

export function addBasemaps(map: L.Map) {
  const custom = import.meta.env.VITE_TILE_URL;
  const list: Basemap[] = custom
    ? [{ name: 'Custom', url: custom, options: { maxZoom: 19, attribution: OSM } }, ...BASEMAPS]
    : BASEMAPS;

  const layers: Record<string, L.TileLayer> = {};
  for (const b of list) {
    layers[b.name] = L.tileLayer(b.url, {
      ...b.options,
      attribution: `${b.options.attribution} · ${DATA_ATTRIBUTION}`,
    });
  }

  const initial = layers[savedChoice() ?? ''] ?? layers[list[0].name];
  initial.addTo(map);
  L.control.layers(layers, undefined, { position: 'topright', collapsed: true }).addTo(map);

  map.on('baselayerchange', (e: L.LayersControlEvent) => {
    try {
      localStorage.setItem(STORAGE_KEY, e.name);
    } catch {
      /* storage unavailable */
    }
  });
}
