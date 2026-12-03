/** Live data layers: Bilbaobizi stations and air-quality stations. */
import * as L from 'leaflet';
import { api } from '../api/client';
import type { AqLevel, AqStation, BikeStation } from '../api/types';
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

function aqPopup(s: AqStation): string {
  return `
    <div class="popup">
      <strong>${esc(s.name)}</strong> <span class="badge level-${s.level}">${LEVEL_LABEL[s.level]}</span>
      <div class="popup-grid">
        <span>NO₂</span><b>${s.no2 ?? '—'} µg/m³</b>
        <span>PM10</span><b>${s.pm10 ?? '—'} µg/m³</b>
      </div>
      <small>Hourly average · ${time(s.measuredAt)} · ${s.source === 'mock' ? '<em>demo data</em>' : 'Open Data Euskadi'}</small>
    </div>`;
}

export interface DataLayers {
  bikes: L.LayerGroup;
  aq: L.LayerGroup;
  refreshAll(): Promise<void>;
}

export function createDataLayers(map: L.Map, statusEl: HTMLElement): DataLayers {
  const bikes = L.layerGroup().addTo(map);
  const aq = L.layerGroup().addTo(map);
  const status = { bikes: 'Loading bike stations…', aq: 'Loading air quality…' };

  const renderStatus = () => {
    statusEl.innerHTML = `<li>${status.bikes}</li><li>${status.aq}</li>`;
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
        L.circleMarker([lat, lon], {
          radius: 7,
          color: '#ffffff',
          weight: 2,
          fillColor: bikeColor(p),
          fillOpacity: 0.95,
        })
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
        L.circleMarker([lat, lon], {
          radius: 12,
          color: '#1f2937',
          weight: 1.5,
          fillColor: LEVEL_COLOR[p.level],
          fillOpacity: 0.85,
        })
          .bindPopup(aqPopup(p))
          .bindTooltip(`${p.name}: ${LEVEL_LABEL[p.level]}`, { direction: 'top' })
          .addTo(aq);
      }
      const demo = fc.features.some((f) => f.properties.source === 'mock') ? ' · <em>demo</em>' : '';
      status.aq = `<b>${fc.features.length}</b> air-quality stations · hour ${time(fc.dataUpdatedAt)}${demo}`;
    } catch (err) {
      status.aq = `Air-quality data unavailable (${esc((err as Error).message)})`;
    }
    renderStatus();
  }

  renderStatus();
  window.setInterval(refreshBikes, BIKE_REFRESH_MS);
  window.setInterval(refreshAq, AQ_REFRESH_MS);

  return {
    bikes,
    aq,
    refreshAll: async () => {
      await Promise.all([refreshBikes(), refreshAq()]);
    },
  };
}
