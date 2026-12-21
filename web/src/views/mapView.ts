import * as L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import type { TravelMode } from '../api/types';
import { addBasemaps } from '../components/basemaps';
import { createChatPanel, chatHtml } from '../components/chatPanel';
import { createDataLayers, LEVEL_COLOR, type PollutionMode } from '../components/layers';
import { createRoutePanel, routeFormHtml } from '../components/routePanel';
import { LEVEL_LABEL, qs } from '../format';
import { store } from '../state/store';

const BILBAO: L.LatLngExpression = [43.2630, -2.9350];

export function createMapView(root: HTMLElement) {
  root.innerHTML = `
    <aside class="panel">
      ${routeFormHtml}
      <section class="card layers">
        <h2>Live layers</h2>
        <label class="toggle"><input type="checkbox" id="layer-bikes" checked /> Bilbaobizi stations</label>
        <label class="toggle"><input type="checkbox" id="layer-aq" checked /> Air-quality stations (NO₂ / PM10)</label>
        <label class="toggle"><input type="checkbox" id="layer-pois" /> Points of interest (Wikidata)</label>
        <label class="field compact">
          <span>Estimated pollution</span>
          <select id="layer-pollution">
            <option value="off">Off</option>
            <option value="NO2">NO₂ surface</option>
            <option value="PM10">PM10 surface</option>
          </select>
        </label>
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
  addBasemaps(map);

  const layers = createDataLayers(map, qs<HTMLElement>(root, '#layer-status'));
  const routePanel = createRoutePanel(root, map);
  qs<HTMLSelectElement>(root, '#layer-pollution').addEventListener('change', (e) => {
    void layers.setPollution((e.target as HTMLSelectElement).value as PollutionMode);
  });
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
  toggle('#layer-pois', layers.pois);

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
