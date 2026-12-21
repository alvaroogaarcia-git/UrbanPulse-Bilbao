import * as L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import type { TravelMode } from '../api/types';
import { addBasemaps } from '../components/basemaps';
import { createChatPanel, chatHtml } from '../components/chatPanel';
import { createDataLayers, LEVEL_COLOR, type PollutionMode } from '../components/layers';
import { createLivePanel, liveHtml } from '../components/livePanel';
import { createRoutePanel, routeFormHtml } from '../components/routePanel';
import { apiLinksHtml, createSearchPanel, searchHtml } from '../components/searchPanel';
import { LEVEL_LABEL, qs } from '../format';
import { t } from '../i18n';
import { store } from '../state/store';

const BILBAO: L.LatLngExpression = [43.2630, -2.9350];

export function createMapView(root: HTMLElement) {
  root.innerHTML = `
    <aside class="panel">
      ${routeFormHtml}
      ${liveHtml}
      <section class="card layers">
        <h2>${t('layers.title')}</h2>
        <label class="toggle"><input type="checkbox" id="layer-bikes" checked /> ${t('layers.bikes')}</label>
        <label class="toggle"><input type="checkbox" id="layer-aq" checked /> ${t('layers.aq')}</label>
        <label class="toggle"><input type="checkbox" id="layer-pois" /> ${t('layers.pois')}</label>
        <label class="field compact">
          <span>${t('layers.pollution')}</span>
          <select id="layer-pollution">
            <option value="off">${t('layers.off')}</option>
            <option value="NO2">${t('layers.no2')}</option>
            <option value="PM10">${t('layers.pm10')}</option>
            <option value="zones-NO2">${t('layers.no2Zones')}</option>
            <option value="zones-PM10">${t('layers.pm10Zones')}</option>
          </select>
        </label>
        <ul class="status" id="layer-status"></ul>
        <ul class="legend" aria-label="${t('layers.legend')}">
          ${(['good', 'fair', 'moderate', 'poor', 'very_poor'] as const)
            .map((l) => `<li><span style="background:${LEVEL_COLOR[l]}"></span>${LEVEL_LABEL[l]}</li>`)
            .join('')}
        </ul>
      </section>
      ${searchHtml}
      ${chatHtml}
      ${apiLinksHtml}
    </aside>
    <div id="map" class="map" role="application" aria-label="${t('map.aria')}"></div>`;

  const map = L.map(qs<HTMLElement>(root, '#map'), { zoomControl: true }).setView(BILBAO, 14);
  addBasemaps(map);

  const layers = createDataLayers(map, qs<HTMLElement>(root, '#layer-status'));
  const routePanel = createRoutePanel(root, map);
  createSearchPanel(root, map);
  createLivePanel(root, (snapshot) => layers.applyLive(snapshot));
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
