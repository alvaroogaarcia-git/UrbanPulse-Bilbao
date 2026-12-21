/** Live data layers: Bilbaobizi, air-quality stations (+ 48 h history), estimated pollution
 * surface and points of interest from Wikidata. */
import * as L from 'leaflet';
import { api } from '../api/client';
import type { AqLevel, AqStation, BikeStation, Poi, PoiCategory } from '../api/types';
import { aqChartSvg } from './aqChart';
import { esc, LEVEL_LABEL, time } from '../format';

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
  museum: 'Museum',
  monument: 'Monument',
  culture: 'Theatre / music',
  religious: 'Church',
  bridge: 'Bridge',
  park: 'Park',
  square: 'Square',
  sport: 'Stadium',
  attraction: 'Attraction',
};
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
        <span>Bikes</span><b>${s.bikesAvailable ?? '—'}</b>
        <span>E-bikes</span><b>${s.ebikesAvailable ?? '—'}</b>
        <span>Free docks</span><b>${s.docksAvailable ?? '—'}</b>
      </div>
      <small>Updated ${time(s.reportedAt)}${s.source === 'mock' ? ' · <em>demo data</em>' : ' · Bilbaobizi'}</small>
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
      <small>Hourly average · ${time(s.measuredAt)} · ${s.source === 'mock' ? '<em>demo data</em>' : 'Open Data Euskadi'}</small>
      <div class="aq-history">${history}</div>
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
      <small>${links || (p.source === 'demo' ? '<em>demo data</em>' : '')}${p.imageUrl ? ' · Image: Wikimedia Commons' : ''}</small>
    </div>`;
}

export type PollutionMode = 'off' | 'NO2' | 'PM10';

export interface DataLayers {
  bikes: L.LayerGroup;
  aq: L.LayerGroup;
  pois: L.LayerGroup;
  refreshAll(): Promise<void>;
  setPollution(mode: PollutionMode): Promise<void>;
}

export function createDataLayers(map: L.Map, statusEl: HTMLElement): DataLayers {
  const pollution = L.layerGroup().addTo(map); // drawn first → below the markers
  const bikes = L.layerGroup().addTo(map);
  const aq = L.layerGroup().addTo(map);
  const pois = L.layerGroup(); // off by default, toggled from the panel
  const canvas = L.canvas({ padding: 0.2 });
  const status = { bikes: 'Loading bike stations…', aq: 'Loading air quality…', pois: '', pollution: '' };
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
      const demo = fc.features.some((f) => f.properties.source === 'mock') ? ' · <em>demo</em>' : '';
      status.bikes = `<b>${fc.features.length}</b> Bilbaobizi stations · <b>${total}</b> bikes · ${time(fc.dataUpdatedAt)}${demo}`;
    } catch (err) {
      status.bikes = `Bike data unavailable (${esc((err as Error).message)})`;
    }
    renderStatus();
  }

  async function refreshAq() {
    try {
      const fc = await api.aqStations();
      aq.clearLayers();
      for (const f of fc.features) {
        const p = f.properties;
        const [lon, lat] = f.geometry.coordinates;
        const marker = L.circleMarker([lat, lon], { radius: 12, color: '#1f2937', weight: 1.5, fillColor: LEVEL_COLOR[p.level], fillOpacity: 0.85 })
          .bindPopup(aqPopup(p, '<small>Loading the last 48 h…</small>'), { maxWidth: 300, minWidth: 280 })
          .bindTooltip(`${p.name}: ${LEVEL_LABEL[p.level]}`, { direction: 'top' })
          .addTo(aq);
        // History is fetched when the popup opens (one request per station, on demand)
        marker.on('popupopen', async () => {
          try {
            const rows = await api.aqHistory(p.stationId);
            marker.setPopupContent(aqPopup(p, aqChartSvg(rows)));
          } catch {
            marker.setPopupContent(aqPopup(p, '<small>History unavailable.</small>'));
          }
        });
      }
      const demo = fc.features.some((f) => f.properties.source === 'mock') ? ' · <em>demo</em>' : '';
      status.aq = `<b>${fc.features.length}</b> air-quality stations · hour ${time(fc.dataUpdatedAt)}${demo}`;
    } catch (err) {
      status.aq = `Air-quality data unavailable (${esc((err as Error).message)})`;
    }
    renderStatus();
    if (pollutionMode !== 'off') await drawPollution();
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
      const demo = fc.features.some((f) => f.properties.source === 'demo') ? ' · <em>demo</em>' : ' · Wikidata';
      status.pois = `<b>${fc.features.length}</b> points of interest${demo}`;
    } catch (err) {
      status.pois = `Points of interest unavailable (${esc((err as Error).message)})`;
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
        ? `Estimated ${label} surface · ${g.stationsUsed} stations · ${g.cellSizeM} m cells · hour ${time(g.referenceHour)}`
        : `No recent ${label} data to estimate the surface`;
    } catch (err) {
      status.pollution = `Pollution surface unavailable (${esc((err as Error).message)})`;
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
  };
}
