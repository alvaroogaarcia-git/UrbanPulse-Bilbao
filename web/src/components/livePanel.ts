/**
 * Real-time air quality (Server-Sent Events) and pollution alerts for the user's saved routes.
 * The server pushes every new hourly update; the browser asks the mobility service which of
 * its saved routes are affected and warns the user (in the panel, a toast and, if allowed,
 * a system notification).
 */
import { ApiError, api } from '../api/client';
import type { AqSnapshot, RouteAlert, SavedRoute } from '../api/types';
import { esc, qs, time, toast } from '../format';
import { t } from '../i18n';
import { store } from '../state/store';

export const liveHtml = `
  <section class="card alerts" id="alerts-card" aria-live="polite">
    <h2>${t('alerts.title')} <span class="live-dot" id="live-dot" data-state="connecting">${t('alerts.connecting')}</span></h2>
    <p class="hint" id="live-status"></p>
    <ul class="alert-list" id="alert-list"></ul>
    <div class="actions">
      <button type="button" class="btn small ghost" id="notif-btn" hidden>${t('alerts.enable')}</button>
      <button type="button" class="btn small ghost" id="demo-spike">${t('alerts.simulate')}</button>
    </div>
  </section>`;

const ROUTES_TTL_MS = 60_000;
const MAX_POINTS = 4000;

function thin(coords: number[][]): number[][] {
  if (coords.length <= MAX_POINTS) return coords.map((c) => [c[0], c[1]]);
  const step = Math.ceil(coords.length / MAX_POINTS);
  const out = coords.filter((_, i) => i % step === 0);
  out.push(coords[coords.length - 1]);
  return out.map((c) => [c[0], c[1]]);
}

export function createLivePanel(root: HTMLElement, onSnapshot: (s: AqSnapshot) => void) {
  const dot = qs(root, '#live-dot');
  const statusEl = qs(root, '#live-status');
  const list = qs(root, '#alert-list');
  const notifBtn = qs<HTMLButtonElement>(root, '#notif-btn');
  const demoBtn = qs<HTMLButtonElement>(root, '#demo-spike');

  let last: AqSnapshot | null = null;
  let routes: SavedRoute[] = [];
  let routesAt = 0;
  let routesUser: string | null = null;
  const notified = new Set<string>();

  function setState(state: 'live' | 'connecting' | 'paused') {
    dot.dataset.state = state;
    dot.textContent = state === 'live' ? t('alerts.live') : state === 'paused' ? t('alerts.paused') : t('alerts.connecting');
  }

  async function savedRoutes(): Promise<SavedRoute[]> {
    const uid = store.user?.id ?? null;
    if (uid !== routesUser || Date.now() - routesAt > ROUTES_TTL_MS) {
      routes = (await api.savedRoutes(50)).items.filter((r) => r.path && r.path.coordinates.length > 1);
      routesAt = Date.now();
      routesUser = uid;
    }
    return routes;
  }

  function render(alerts: RouteAlert[], nRoutes: number) {
    if (!alerts.length) {
      list.innerHTML = `<li class="alert-ok">${t('alerts.none', { n: nRoutes })}</li>`;
      return;
    }
    list.innerHTML = alerts
      .map((a) => {
        const why = [
          a.exposureIndex !== null && a.reasons.includes('exposure_above_who') ? t('alert.exposure', { i: a.exposureIndex }) : '',
          a.stations.length ? t('alert.near', { stations: a.stations.map(esc).join(', ') }) : '',
        ].filter(Boolean).join(' · ');
        return `<li class="alert alert-${a.severity}"><strong>${esc(a.name)}</strong>
          <span class="badge">${a.severity === 'danger' ? t('alert.danger') : t('alert.warning')}</span><small>${why}</small></li>`;
      })
      .join('');
  }

  function notify(alerts: RouteAlert[], snap: AqSnapshot) {
    for (const a of alerts) {
      const key = `${a.routeId}:${a.severity}:${snap.demo ? snap.sentAt : snap.referenceHour}`;
      if (notified.has(key)) continue;
      notified.add(key);
      const title = t('alert.notif', { name: a.name });
      toast(`${title} · ${a.severity === 'danger' ? t('alert.danger') : t('alert.warning')}`, 'error');
      if ('Notification' in window && Notification.permission === 'granted') {
        try {
          new Notification(title, { body: a.stations.length ? t('alert.near', { stations: a.stations.join(', ') }) : '', tag: a.routeId });
        } catch {
          /* some browsers only allow notifications from a service worker */
        }
      }
    }
  }

  async function evaluate() {
    const snap = last;
    if (!snap) return;
    const demo = snap.demo ? ` · <em>${t('alerts.simulatedBadge')}</em>` : '';
    statusEl.innerHTML = t('alerts.lastUpdate', { time: time(snap.referenceHour) }) + demo;
    if (!store.isLoggedIn) {
      list.innerHTML = `<li class="alert-ok">${t('alerts.loginHint')}</li>`;
      return;
    }
    try {
      const mine = await savedRoutes();
      if (!mine.length) {
        list.innerHTML = `<li class="alert-ok">${t('alerts.noRoutes')}</li>`;
        return;
      }
      const alerts = await api.routeAlerts(
        mine.map((r) => ({ id: r.id, name: r.name, coordinates: thin(r.path!.coordinates) })),
        snap.stations,
      );
      render(alerts, mine.length);
      notify(alerts, snap);
    } catch {
      /* alerts are best-effort; the map still updates */
    }
  }

  // ---- the stream (EventSource reconnects by itself after errors) ----
  if ('EventSource' in window) {
    const es = new EventSource(api.liveUrl());
    es.addEventListener('open', () => setState('live'));
    es.addEventListener('error', () => setState(es.readyState === EventSource.CLOSED ? 'paused' : 'connecting'));
    es.addEventListener('aq-update', (ev) => {
      setState('live');
      try {
        last = JSON.parse((ev as MessageEvent<string>).data) as AqSnapshot;
      } catch {
        return;
      }
      onSnapshot(last);
      void evaluate();
    });
  } else {
    setState('paused');
  }

  store.subscribe(() => {
    routesAt = 0; // login / logout / profile change → reload the saved routes
    void evaluate();
  });

  // ---- notification permission ----
  if ('Notification' in window && Notification.permission === 'default') {
    notifBtn.hidden = false;
    notifBtn.addEventListener('click', async () => {
      await Notification.requestPermission();
      notifBtn.hidden = Notification.permission !== 'default';
    });
  }

  // ---- demo: simulated pollution episode (development servers only) ----
  demoBtn.addEventListener('click', async () => {
    demoBtn.disabled = true;
    try {
      routesAt = 0;
      const r = await api.demoSpike();
      toast(t('alerts.simulated', { station: r.station, v: r.no2 }), 'info');
    } catch (err) {
      toast(err instanceof ApiError && err.status === 404 ? t('alerts.demoOff') : t('common.actionFailed'), 'error');
    } finally {
      demoBtn.disabled = false;
    }
  });

  return {
    /** Re-check alerts now (e.g. after a route was saved). */
    refresh() {
      routesAt = 0;
      void evaluate();
    },
  };
}
