/** Semantic search of points of interest ("somewhere quiet with art near the river"). */
import * as L from 'leaflet';
import { ApiError, api } from '../api/client';
import type { PoiSearchHit } from '../api/types';
import { esc, qs } from '../format';
import { t } from '../i18n';
import { POI_COLOR, POI_LABEL, poiPopup } from './layers';

export const searchHtml = `
  <section class="card search">
    <h2>${t('search.title')}</h2>
    <form id="search-form" class="input-row">
      <input id="search-q" minlength="2" maxlength="200" autocomplete="off" placeholder="${esc(t('search.placeholder'))}" aria-label="${esc(t('search.title'))}" />
      <button class="btn small" type="submit">${t('search.button')}</button>
    </form>
    <div id="search-results" aria-live="polite"></div>
  </section>`;

export function createSearchPanel(root: HTMLElement, map: L.Map) {
  const form = qs<HTMLFormElement>(root, '#search-form');
  const input = qs<HTMLInputElement>(root, '#search-q');
  const box = qs(root, '#search-results');
  const layer = L.layerGroup().addTo(map);
  let hits: PoiSearchHit[] = [];

  function open(p: PoiSearchHit) {
    map.setView([p.lat, p.lon], Math.max(map.getZoom(), 16));
    L.popup({ maxWidth: 260 }).setLatLng([p.lat, p.lon]).setContent(poiPopup(p)).openOn(map);
  }

  form.addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const q = input.value.trim();
    if (q.length < 2) return;
    box.innerHTML = `<p class="hint">${t('search.searching')}</p>`;
    try {
      const res = await api.searchPois(q);
      hits = res.results;
      layer.clearLayers();
      hits.forEach((p, n) =>
        L.marker([p.lat, p.lon], {
          icon: L.divIcon({ className: 'poi-pin', html: `<span style="background:${POI_COLOR}">${n + 1}</span>`, iconSize: [22, 22], iconAnchor: [11, 11] }),
        }).bindPopup(poiPopup(p), { maxWidth: 260 }).addTo(layer),
      );
      if (hits.length) map.fitBounds(L.latLngBounds(hits.map((p) => [p.lat, p.lon] as [number, number])), { padding: [40, 40], maxZoom: 16 });
      box.innerHTML = hits.length
        ? `<p class="hint">${res.mode === 'semantic' ? t('search.semantic') : t('search.text')}</p>
           <ol class="route-pois">${hits
             .map((p, n) => `<li><button type="button" class="poi-chip" data-hit="${n}"><b>${n + 1}</b> ${esc(p.name)}
               <small>${POI_LABEL[p.category]}${p.score !== null ? ` · ${t('search.match', { p: Math.round(p.score * 100) })}` : ''}</small></button></li>`)
             .join('')}</ol>`
        : `<p class="hint">${t('search.none')}</p>`;
      box.querySelectorAll<HTMLButtonElement>('[data-hit]').forEach((b) => b.addEventListener('click', () => open(hits[Number(b.dataset.hit)])));
    } catch (err) {
      box.innerHTML = `<p class="notice">${t('search.error', { err: esc(err instanceof ApiError ? err.message : String(err)) })}</p>`;
    }
  });
}

export const apiLinksHtml = `
  <section class="card api-links">
    <h2>${t('api.title')}</h2>
    <p class="hint">${t('api.intro')}</p>
    <ul>
      <li><a href="${api.ldUrl('dataset', undefined, 'ttl')}" target="_blank" rel="noopener">${t('api.ttl')}</a></li>
      <li><a href="${api.ldUrl('dataset', undefined, 'jsonld')}" target="_blank" rel="noopener">${t('api.jsonld')}</a></li>
      <li><a href="${api.graphqlUrl()}" target="_blank" rel="noopener">${t('api.graphql')}</a></li>
      <li><a href="${api.docsUrl()}" target="_blank" rel="noopener">${t('api.rest')}</a></li>
    </ul>
  </section>`;
