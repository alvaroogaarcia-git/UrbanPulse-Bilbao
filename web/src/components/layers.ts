/** Live data layers: Bilbaobizi, air-quality stations (+ 48 h history), estimated pollution
 * surface and points of interest from Wikidata. */
import * as L from 'leaflet';
import { api } from '../api/client';
import type { AqLevel, AqSnapshot, AqStation, BikeStation, FeatureCollection, Poi, PoiCategory } from '../api/types';
import { aqChartSvg } from './aqChart';
import { esc, LEVEL_LABEL, time } from '../format';
import { t } from '../i18n';

// European Air Quality Index colour scale (EEA)
export const LEVEL_COLOR: Record<AqLevel, string> = {
  good: '#50F0E6',
  fair: '#50CCAA',
  moderate: '#F0E641',
  poor: '#FF5050',
  very_poor: '#960032',
  unknown: '#9ca3af',
};

export const POI_LABEL: Record<PoiCategory, string> = {
  museum: t('poi.museum'),
  monument: t('poi.monument'),
  culture: t('poi.culture'),
  religious: t('poi.religious'),
  bridge: t('poi.bridge'),
  park: t('poi.park'),
  square: t('poi.square'),
  sport: t('poi.sport'),
  attraction: t('poi.attraction'),
};

/** "Linked Data: Turtle · JSON-LD" links to the resource's own RDF description. */
export function ldLinks(kind: 'bike-stations' | 'air-quality-stations' | 'pois', id: string): string {
  const a = (fmt: 'ttl' | 'jsonld', label: string) =>
    `<a href="${esc(api.ldUrl(kind, id, fmt))}" target="_blank" rel="noopener">${label}</a>`;
  return `<span class="ld-links">${t('popup.linkedData')}: ${a('ttl', 'Turtle')} · ${a('jsonld', 'JSON-LD')}</span>`;
}
export const POI_COLOR = '#7c3aed';

const BIKE_REFRESH_MS = 60_000;
const AQ_REFRESH_MS = 10 * 60_000;

function bikeColor(s: BikeStation): string {
  if (s.isRenting === false) return '#9ca3af';
  const n = s.bikesAvailable ?? 0;
  if (n === 0) return '#dc2626';
  if (n < 3) return '#f59e0b';
  return '#0f766e';
}

function bikePopup(s: BikeStation): string {
  return `
    <div class="popup">
      <strong>${esc(s.name)}</strong>
      <div class="popup-grid">
        <span>${t('popup.bikes')}</span><b>${s.bikesAvailable ?? '—'}</b>
        <span>${t('popup.ebikes')}</span><b>${s.ebikesAvailable ?? '—'}</b>
        <span>${t('popup.docks')}</span><b>${s.docksAvailable ?? '—'}</b>
      </div>
      <small>${t('popup.updated', { time: time(s.reportedAt) })}${s.source === 'mock' ? ` · <em>${t('common.demoData')}</em>` : ' · Bilbaobizi'}</small>
      <small>${ldLinks('bike-stations', s.stationId)}</small>
    </div>`;
}

function aqPopup(s: AqStation, history: string): string {
  return `
    <div class="popup">
      <strong>${esc(s.name)}</strong> <span class="badge level-${s.level}">${LEVEL_LABEL[s.level]}</span>
      <div class="popup-grid">
        <span>NO₂</span><b>${s.no2 ?? '—'} µg/m³</b>
        <span>PM10</span><b>${s.pm10 ?? '—'} µg/m³</b>
      </div>
      <small>${t('popup.hourly')} · ${time(s.measuredAt)} · ${s.source === 'mock' ? `<em>${t('common.demoData')}</em>` : s.source === 'demo' ? `<em>${t('alerts.simulatedBadge')}</em>` : 'Open Data Euskadi'}</small>
      <div class="aq-history">${history}</div>
      <small>${ldLinks('air-quality-stations', s.stationId)}</small>
    </div>`;
}

/** Popup for a Wikidata point of interest (also used by the route panel). */
export function poiPopup(p: Poi): string {
  const links = [
    p.wikipediaUrl ? `<a href="${esc(p.wikipediaUrl)}" target="_blank" rel="noopener">Wikipedia</a>` : '',
    p.wikidataUrl ? `<a href="${esc(p.wikidataUrl)}" target="_blank" rel="noopener">Wikidata</a>` : '',
  ].filter(Boolean).join(' · ');
  return `
    <div class="popup poi-popup">
      ${p.imageUrl ? `<img src="${esc(p.imageUrl)}" alt="${esc(p.name)}" loading="lazy" />` : ''}
      <strong>${esc(p.name)}</strong> <span class="badge poi-badge">${POI_LABEL[p.category]}</span>
      ${p.description ? `<p>${esc(p.description)}</p>` : ''}
      <small>${links || (p.source === 'demo' ? `<em>${t('common.demoData')}</em>` : '')}${p.imageUrl ? ` · ${t('popup.image')}` : ''}</small>
      <small>${ldLinks('pois', p.poiId)}</small>
    </div>`;
}

export type PollutionMode = 'off' | 'NO2' | 'PM10';

export interface DataLayers {
  bikes: L.LayerGroup;
  aq: L.LayerGroup;
  pois: L.LayerGroup;
  refreshAll(): Promise<void>;
  setPollution(mode: PollutionMode): Promise<void>;
  /** Redraw the air-quality stations from a live (SSE) update. */
  applyLive(snapshot: AqSnapshot): void;
}

export function createDataLayers(map: L.Map, statusEl: HTMLElement): DataLayers {
  const pollution = L.layerGroup().addTo(map); // drawn first → below the markers
  const bikes = L.layerGroup().addTo(map);
  const aq = L.layerGroup().addTo(map);
  const pois = L.layerGroup(); // off by default, toggled from the panel
  const canvas = L.canvas({ padding: 0.2 });
  const status = { bikes: t('status.loadingBikes'), aq: t('status.loadingAq'), pois: '', pollution: '' };
  let pollutionMode: PollutionMode = 'off';

  const renderStatus = () => {
    statusEl.innerHTML = [status.bikes, status.aq, status.pois, status.pollution]
      .filter(Boolean)
      .map((s) => `<li>${s}</li>`)
      .join('');
  };

  async function refreshBikes() {
    try {
      const fc = await api.bikeStations();
      bikes.clearLayers();
      let total = 0;
      for (const f of fc.features) {
        const p = f.properties;
        total += p.bikesAvailable ?? 0;
        const [lon, lat] = f.geometry.coordinates;
        L.circleMarker([lat, lon], { radius: 7, color: '#ffffff', weight: 2, fillColor: bikeColor(p), fillOpacity: 0.95 })
          .bindPopup(bikePopup(p))
          .addTo(bikes);
      }
      const demo = fc.features.some((f) => f.properties.source === 'mock') ? ` · <em>${t('common.demo')}</em>` : '';
      status.bikes = t('status.bikes', { n: fc.features.length, bikes: total, time: time(fc.dataUpdatedAt) }) + demo;
    } catch (err) {
      status.bikes = t('status.bikesErr', { err: esc((err as Error).message) });
    }
    renderStatus();
  }

  function drawAq(fc: FeatureCollection<AqStation>) {
    aq.clearLayers();
    for (const f of fc.features) {
      const p = f.properties;
      const [lon, lat] = f.geometry.coordinates;
      const marker = L.circleMarker([lat, lon], {
        radius: 12, color: p.source === 'demo' ? '#dc2626' : '#1f2937', weight: p.source === 'demo' ? 3 : 1.5,
        fillColor: LEVEL_COLOR[p.level], fillOpacity: 0.85,
      })
        .bindPopup(aqPopup(p, `<small>${t('popup.loadingHistory')}</small>`), { maxWidth: 300, minWidth: 280 })
        .bindTooltip(`${p.name}: ${LEVEL_LABEL[p.level]}`, { direction: 'top' })
        .addTo(aq);
      // History is fetched when the popup opens (one request per station, on demand)
      marker.on('popupopen', async () => {
        try {
          const rows = await api.aqHistory(p.stationId);
          marker.setPopupContent(aqPopup(p, aqChartSvg(rows)));
        } catch {
          marker.setPopupContent(aqPopup(p, `<small>${t('popup.historyUnavailable')}</small>`));
        }
      });
    }
    const demo = fc.features.some((f) => f.properties.source === 'mock') ? ` · <em>${t('common.demo')}</em>` : '';
    status.aq = t('status.aq', { n: fc.features.length, time: time(fc.dataUpdatedAt) }) + demo;
    renderStatus();
  }

  async function refreshAq() {
    try {
      drawAq(await api.aqStations());
    } catch (err) {
      status.aq = t('status.aqErr', { err: esc((err as Error).message) });
      renderStatus();
    }
    if (pollutionMode !== 'off') await drawPollution();
  }

  function applyLive(snap: AqSnapshot) {
    drawAq({
      type: 'FeatureCollection',
      dataUpdatedAt: snap.referenceHour,
      features: snap.stations.map((s) => ({
        type: 'Feature',
        geometry: { type: 'Point', coordinates: [s.lon, s.lat] },
        properties: {
          stationId: s.stationId, name: s.name, municipality: null, stationType: null, measuredAt: s.measuredAt,
          no2: s.no2, pm10: s.pm10, level: s.level, source: s.source,
        },
      })),
    });
    if (pollutionMode !== 'off' && !snap.demo) void drawPollution();
  }

  async function loadPois() {
    try {
      const fc = await api.pois();
      pois.clearLayers();
      for (const f of fc.features) {
        const [lon, lat] = f.geometry.coordinates;
        L.circleMarker([lat, lon], { radius: 6, color: '#ffffff', weight: 1.5, fillColor: POI_COLOR, fillOpacity: 0.9 })
          .bindPopup(poiPopup(f.properties), { maxWidth: 260 })
          .bindTooltip(f.properties.name, { direction: 'top' })
          .addTo(pois);
      }
      const demo = fc.features.some((f) => f.properties.source === 'demo') ? ` · <em>${t('common.demo')}</em>` : ' · Wikidata';
      status.pois = t('status.pois', { n: fc.features.length }) + demo;
    } catch (err) {
      status.pois = t('status.poisErr', { err: esc((err as Error).message) });
    }
    renderStatus();
  }

  async function drawPollution() {
    pollution.clearLayers();
    if (pollutionMode === 'off') {
      status.pollution = '';
      renderStatus();
      return;
    }
    try {
      const g = await api.aqGrid(pollutionMode);
      const dLat = g.latStep / 2, dLon = g.lonStep / 2;
      for (const c of g.cells) {
        L.rectangle(
          [[c.lat - dLat, c.lon - dLon], [c.lat + dLat, c.lon + dLon]],
          { renderer: canvas, stroke: false, fillColor: LEVEL_COLOR[c.level], fillOpacity: 0.35, interactive: false },
        ).addTo(pollution);
      }
      const label = g.pollutant === 'NO2' ? 'NO₂' : 'PM10';
      status.pollution = g.cells.length
        ? t('status.surface', { p: label, n: g.stationsUsed, cell: g.cellSizeM, time: time(g.referenceHour) })
        : t('status.noSurface', { p: label });
    } catch (err) {
      status.pollution = t('status.surfaceErr', { err: esc((err as Error).message) });
    }
    renderStatus();
  }

  renderStatus();
  window.setInterval(refreshBikes, BIKE_REFRESH_MS);
  window.setInterval(refreshAq, AQ_REFRESH_MS);

  return {
    bikes,
    aq,
    pois,
    refreshAll: async () => {
      await Promise.all([refreshBikes(), refreshAq(), loadPois()]);
    },
    setPollution: async (mode) => {
      pollutionMode = mode;
      await drawPollution();
    },
    applyLive,
  };
}
