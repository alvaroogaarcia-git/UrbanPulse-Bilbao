/** 48-hour NO₂ / PM10 line chart as inline SVG (no chart library needed). */
import type { AqMeasurement } from '../api/types';
import { locale, t } from '../i18n';

const W = 270, H = 120, PAD = { l: 28, r: 8, t: 10, b: 20 };
const SERIES = [
  { key: 'NO2', label: 'NO₂', color: '#d97706' },
  { key: 'PM10', label: 'PM10', color: '#7c3aed' },
] as const;

export function aqChartSvg(rows: AqMeasurement[]): string {
  const data = rows.filter((r) => r.pollutant === 'NO2' || r.pollutant === 'PM10');
  if (data.length < 2) return `<p class="chart-empty">${t('chart.empty')}</p>`;
  const times = data.map((r) => new Date(r.measuredAt).getTime());
  const t0 = Math.min(...times), t1 = Math.max(...times);
  const vmax = Math.max(45, ...data.map((r) => r.valueUgm3)) * 1.1;
  const x = (t: number) => PAD.l + ((t - t0) / Math.max(1, t1 - t0)) * (W - PAD.l - PAD.r);
  const y = (v: number) => H - PAD.b - (v / vmax) * (H - PAD.t - PAD.b);

  const lines = SERIES.map((s) => {
    const pts = data
      .filter((r) => r.pollutant === s.key)
      .sort((a, b) => a.measuredAt.localeCompare(b.measuredAt))
      .map((r) => `${x(new Date(r.measuredAt).getTime()).toFixed(1)},${y(r.valueUgm3).toFixed(1)}`);
    return pts.length > 1 ? `<polyline fill="none" stroke="${s.color}" stroke-width="1.8" points="${pts.join(' ')}"/>` : '';
  }).join('');

  const fmt = (t: number) => new Date(t).toLocaleString(locale, { weekday: 'short', hour: '2-digit', minute: '2-digit' });
  const guide = y(40); // EAQI "fair" threshold for NO₂ (40 µg/m³)
  return `
    <svg class="aq-chart" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img" aria-label="${t('chart.aria')}">
      <line x1="${PAD.l}" x2="${W - PAD.r}" y1="${H - PAD.b}" y2="${H - PAD.b}" stroke="#cbd5d1"/>
      <line x1="${PAD.l}" x2="${W - PAD.r}" y1="${guide.toFixed(1)}" y2="${guide.toFixed(1)}" stroke="#9ca3af" stroke-dasharray="3 3"/>
      <text x="${PAD.l - 4}" y="${(guide + 3).toFixed(1)}" text-anchor="end" font-size="8" fill="#6b7280">40</text>
      <text x="${PAD.l - 4}" y="${PAD.t + 6}" text-anchor="end" font-size="8" fill="#6b7280">${Math.round(vmax)}</text>
      <text x="${PAD.l - 4}" y="${H - PAD.b}" text-anchor="end" font-size="8" fill="#6b7280">0</text>
      ${lines}
      <text x="${PAD.l}" y="${H - 6}" font-size="8" fill="#6b7280">${fmt(t0)}</text>
      <text x="${W - PAD.r}" y="${H - 6}" text-anchor="end" font-size="8" fill="#6b7280">${fmt(t1)}</text>
    </svg>
    <div class="chart-legend">${SERIES.map((s) => `<span><i style="background:${s.color}"></i>${s.label}</span>`).join('')}<span>${t('chart.dashed')}</span></div>`;
}
