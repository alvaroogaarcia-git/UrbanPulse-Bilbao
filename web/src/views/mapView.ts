import * as L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import type { TravelMode } from '../api/types';
import { createChatPanel, chatHtml } from '../components/chatPanel';
import { createDataLayers, LEVEL_COLOR } from '../components/layers';
import { createRoutePanel, routeFormHtml } from '../components/routePanel';
import { LEVEL_LABEL, qs } from '../format';
import { store } from '../state/store';

const BILBAO: L.LatLngExpression = [43.2630, -2.9350];
const TILE_URL =
  import.meta.env.VITE_TILE_URL ?? 'https://{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png';

export function createMapView(root: HTMLElement) {
  root.innerHTML = `
    <aside class="panel">
      ${routeFormHtml}
      <section class="card layers">
        <h2>Live layers</h2>
        <label class="toggle"><input type="checkbox" id="layer-bikes" checked /> Bilbaobizi stations</label>
        <label class="toggle"><input type="checkbox" id="layer-aq" checked /> Air quality (NO₂ / PM10)</label>
        <ul class="status" id="layer-status"></ul>
        <ul class="legend" aria-label="Air quality legend">
          ${(['good', 'fair', 'moderate', 'poor', 'very_poor'] as const)
            .map((l) => `<li><span style="background:${LEVEL_COLOR[l]}"></span>${LEVEL_LABEL[l]}</li>`)
            .join('')}
        </ul>
      </section>
      ${chatHtml}
    </aside>
    <div id="map" class="map" role="application" aria-label="Map of Bilbao"></div>`;

  const map = L.map(qs<HTMLElement>(root, '#map'), { zoomControl: true }).setView(BILBAO, 14);
  // Base map: CARTO "Voyager" raster tiles (OpenStreetMap data). The volunteer-run
  // tile.openstreetmap.org servers block many app domains (e.g. *.app.github.dev) under
  // their tile usage policy, so they are not suitable for an app. Override with VITE_TILE_URL.
  L.tileLayer(TILE_URL, {
    maxZoom: 20,
    subdomains: 'abcd',
    attribution:
      '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors · ' +
      '&copy; <a href="https://carto.com/attributions">CARTO</a> · ' +
      'Bilbaobizi (CC BY 4.0) · Open Data Euskadi (CC BY 4.0) · Routing © openrouteservice.org',
  }).addTo(map);

  const layers = createDataLayers(map, qs<HTMLElement>(root, '#layer-status'));
  const routePanel = createRoutePanel(root, map);
  createChatPanel(root, {
    onPlan: (plan) => routePanel.showPlan(plan),
    currentMode: () => (root.querySelector<HTMLInputElement>('input[name="mode"]:checked')?.value ?? 'walking') as TravelMode,
  });

  const toggle = (id: string, layer: L.LayerGroup) =>
    qs<HTMLInputElement>(root, id).addEventListener('change', (e) => {
      if ((e.target as HTMLInputElement).checked) layer.addTo(map);
      else layer.remove();
    });
  toggle('#layer-bikes', layers.bikes);
  toggle('#layer-aq', layers.aq);

  void layers.refreshAll();

  let defaultModeApplied = false;
  return {
    onShow() {
      // The container may have been hidden: let Leaflet recompute its size
      window.setTimeout(() => map.invalidateSize(), 0);
      if (!defaultModeApplied && store.user) {
        routePanel.setDefaultMode(store.user.defaultMode);
        defaultModeApplied = true;
      }
      if (store.pendingRoute) {
        routePanel.showSavedRoute(store.pendingRoute);
        store.pendingRoute = null;
      }
    },
  };
}
