/** Formatting + DOM helpers shared by the views. */
import type { AqLevel, TravelMode } from './api/types';
import { locale, t } from './i18n';

const HTML_ESCAPES: Record<string, string> = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
export const esc = (v: unknown) => String(v ?? '').replace(/[&<>"']/g, (c) => HTML_ESCAPES[c]);

export const km = (m: number) => (m >= 1000 ? `${(m / 1000).toFixed(m >= 10000 ? 0 : 1)} km` : `${Math.round(m)} m`);
export const minutes = (s: number) => {
  const m = Math.round(s / 60);
  return m >= 60 ? `${Math.floor(m / 60)} h ${m % 60} min` : `${m} min`;
};
export const grams = (g: number) => (g >= 1000 ? `${(g / 1000).toFixed(2)} kg` : `${Math.round(g)} g`);
/** Hour of a measurement; the day too when it is not today (delayed open-data publication). */
export const time = (iso: string | null) => {
  if (!iso) return '—';
  const d = new Date(iso);
  const hm = d.toLocaleTimeString(locale, { hour: '2-digit', minute: '2-digit' });
  return d.toDateString() === new Date().toDateString()
    ? hm
    : `${d.toLocaleDateString(locale, { day: 'numeric', month: 'short' })} ${hm}`;
};
export const dateTime = (iso: string | null) =>
  iso ? new Date(iso).toLocaleString(locale, { dateStyle: 'medium', timeStyle: 'short' }) : '—';

export const MODE_LABEL: Record<TravelMode, string> = { walking: t('mode.walking'), cycling: t('mode.cycling'), ebike: t('mode.ebike') };

export const LEVEL_LABEL: Record<AqLevel, string> = {
  good: t('level.good'),
  fair: t('level.fair'),
  moderate: t('level.moderate'),
  poor: t('level.poor'),
  very_poor: t('level.very_poor'),
  unknown: t('level.unknown'),
};

/** Exposure index: 1.0 = WHO 2021 24-h guideline. */
export function exposureClass(index: number | null): 'low' | 'mid' | 'high' | 'none' {
  if (index === null) return 'none';
  if (index < 0.75) return 'low';
  if (index < 1.0) return 'mid';
  return 'high';
}

let toastTimer: number | undefined;
export function toast(message: string, kind: 'info' | 'error' | 'success' = 'info') {
  const el = document.getElementById('toast');
  if (!el) return;
  el.textContent = message;
  el.className = `toast toast-${kind}`;
  el.hidden = false;
  window.clearTimeout(toastTimer);
  toastTimer = window.setTimeout(() => (el.hidden = true), 4500);
}

export function qs<T extends Element = HTMLElement>(root: ParentNode, selector: string): T {
  const el = root.querySelector<T>(selector);
  if (!el) throw new Error(`Missing element ${selector}`);
  return el;
}
