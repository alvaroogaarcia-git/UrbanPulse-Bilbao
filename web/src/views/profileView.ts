import { ApiError, api } from '../api/client';
import type { Dashboard, SavedRoute, TravelMode } from '../api/types';
import { dateTime, esc, exposureClass, grams, km, LEVEL_LABEL, MODE_LABEL, minutes, qs, time, toast } from '../format';
import { store } from '../state/store';

export function createProfileView(root: HTMLElement) {
  let routes: SavedRoute[] = [];

  function renderDashboard(d: Dashboard) {
    const s = d.stats;
    const aq = d.airQuality;
    const degraded = d.degraded.length
      ? `<p class="notice">Some data is temporarily unavailable: ${d.degraded.map(esc).join(', ')}.</p>`
      : '';
    qs(root, '#dash').innerHTML = `
      ${degraded}
      <div class="kpis">
        <div class="kpi accent"><span>CO₂ saved · 30 days</span><strong>${s ? `${s.co2SavedKg.toFixed(2)} kg` : '—'}</strong></div>
        <div class="kpi"><span>Distance · 30 days</span><strong>${s ? `${s.distanceKm} km` : '—'}</strong></div>
        <div class="kpi"><span>Trips · 30 days</span><strong>${s ? s.trips : '—'}</strong></div>
        <div class="kpi"><span>Average exposure</span><strong><span class="exp exp-${exposureClass(s?.avgExposureIndex ?? null)}">${s?.avgExposureIndex ?? 'n/a'}</span></strong></div>
      </div>
      <div class="city">
        <div><span>Bilbao air now</span><strong>${aq?.worstStation ? `<span class="badge level-${aq.worstStation.level}">${LEVEL_LABEL[aq.worstStation.level]}</span>` : '—'}</strong>
          <small>${aq ? `NO₂ avg ${aq.avgNo2 ?? '—'} µg/m³ · PM10 avg ${aq.avgPm10 ?? '—'} µg/m³ · hour ${time(aq.referenceHour)}${aq.source === 'mock' ? ' · demo data' : ''}` : 'Unavailable'}</small></div>
        <div><span>Bilbaobizi now</span><strong>${d.bikes ? d.bikes.bikesAvailable : '—'}</strong>
          <small>${d.bikes ? `bikes in ${d.bikes.stationsOnline} stations · ${d.bikes.ebikesAvailable} e-bikes` : 'Unavailable'}</small></div>
      </div>
      ${
        s && Object.keys(s.byMode).length
          ? `<p class="by-mode">${Object.entries(s.byMode)
              .map(([m, v]) => `<span>${MODE_LABEL[m as TravelMode] ?? esc(m)}: ${v.trips} trips · ${v.distanceKm} km</span>`)
              .join('')}</p>`
          : ''
      }`;

    const trips = d.recentTrips ?? [];
    qs(root, '#trips').innerHTML = trips.length
      ? `<table class="table">
          <thead><tr><th>When</th><th>Mode</th><th>Distance</th><th>Exposure</th><th>CO₂ saved</th></tr></thead>
          <tbody>${trips
            .map(
              (t) => `<tr><td>${dateTime(t.travelledAt)}</td><td>${MODE_LABEL[t.mode]}</td><td>${km(t.distanceM)}</td>
                <td><span class="exp exp-${exposureClass(t.exposureIndex)}">${t.exposureIndex ?? 'n/a'}</span></td><td>${grams(t.co2SavedG)}</td></tr>`,
            )
            .join('')}</tbody></table>`
      : `<p class="empty">No trips yet. Plan a route on the map and press “I did this trip”.</p>`;
  }

  function renderRoutes() {
    qs(root, '#routes').innerHTML = routes.length
      ? `<ul class="saved">${routes
          .map(
            (r) => `
          <li data-id="${esc(r.id)}">
            <div>
              <strong>${esc(r.name)}</strong>
              <small>${MODE_LABEL[r.mode]} · ${km(r.distanceM)} · ${minutes(r.durationS)} · exposure
                <span class="exp exp-${exposureClass(r.exposureIndex)}">${r.exposureIndex ?? 'n/a'}</span> · ${grams(r.co2SavedG)} CO₂</small>
            </div>
            <div class="actions">
              <button type="button" class="btn small" data-act="show">Show on map</button>
              <button type="button" class="btn small ghost" data-act="trip">Log trip</button>
              <button type="button" class="btn small ghost" data-act="rename">Rename</button>
              <button type="button" class="btn small danger" data-act="delete">Delete</button>
            </div>
          </li>`,
          )
          .join('')}</ul>`
      : `<p class="empty">No saved routes yet.</p>`;
  }

  function renderSettings() {
    const u = store.user;
    if (!u) return;
    qs(root, '#settings').innerHTML = `
      <form id="settings-form" class="stack">
        <label class="field"><span>Name</span><input name="displayName" maxlength="80" value="${esc(u.displayName)}" required /></label>
        <label class="field"><span>Default mode</span>
          <select name="defaultMode">${(['walking', 'cycling', 'ebike'] as const)
            .map((m) => `<option value="${m}" ${u.defaultMode === m ? 'selected' : ''}>${MODE_LABEL[m]}</option>`)
            .join('')}</select></label>
        <label class="check"><input type="checkbox" name="consentHistory" ${u.consentHistory ? 'checked' : ''} />
          <span>Keep my trip history (needed for CO₂ statistics)</span></label>
        <button class="btn" type="submit">Save settings</button>
      </form>
      <div class="gdpr">
        <h3>Your data</h3>
        <p>Signed in as <strong>${esc(u.email)}</strong>.</p>
        <p id="sign-in-methods" class="muted"></p>
        <button type="button" class="btn ghost" id="export-btn">Download my data (JSON)</button>
        <button type="button" class="btn danger" id="delete-btn">Delete my account</button>
      </div>`;
    void api
      .signInMethods()
      .then((m) => {
        const names: Record<string, string> = { google: 'Google', github: 'GitHub', claude: 'Claude' };
        const list = [...(m.password ? ['email + password'] : []), ...m.providers.map((p) => names[p] ?? p)];
        qs(root, '#sign-in-methods').textContent = `Sign-in methods: ${list.join(', ') || '—'}`;
      })
      .catch(() => undefined);

    qs<HTMLFormElement>(root, '#settings-form').addEventListener('submit', async (ev) => {
      ev.preventDefault();
      const fd = new FormData(ev.target as HTMLFormElement);
      try {
        const user = await api.updateMe({
          displayName: String(fd.get('displayName')),
          defaultMode: fd.get('defaultMode') as TravelMode,
          consentHistory: fd.get('consentHistory') === 'on',
        });
        store.setUser(user);
        toast('Settings saved', 'success');
      } catch (err) {
        toast(err instanceof ApiError ? err.message : 'Could not save settings', 'error');
      }
    });

    qs(root, '#export-btn').addEventListener('click', async () => {
      try {
        const data = await api.exportMe();
        const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }));
        const a = Object.assign(document.createElement('a'), { href: url, download: 'urbanpulse-export.json' });
        a.click();
        URL.revokeObjectURL(url);
      } catch (err) {
        toast(err instanceof ApiError ? err.message : 'Export failed', 'error');
      }
    });

    qs(root, '#delete-btn').addEventListener('click', async () => {
      if (!window.confirm('Delete your account, saved routes and trip history permanently?')) return;
      try {
        await api.deleteMe();
        store.logout();
        toast('Your account and data were deleted', 'success');
        location.hash = '#/map';
      } catch (err) {
        toast(err instanceof ApiError ? err.message : 'Could not delete the account', 'error');
      }
    });
  }

  async function load() {
    root.innerHTML = `
      <h1>Hello, ${esc(store.user?.displayName ?? '')}</h1>
      <section class="card"><h2>My impact</h2><div id="dash"><p class="empty">Loading…</p></div></section>
      <div class="grid-2">
        <section class="card"><h2>Saved routes</h2><div id="routes"><p class="empty">Loading…</p></div></section>
        <section class="card"><h2>Recent trips</h2><div id="trips"><p class="empty">Loading…</p></div></section>
      </div>
      <section class="card"><h2>Settings &amp; privacy</h2><div id="settings"></div></section>`;
    renderSettings();
    qs(root, '#routes').addEventListener('click', onRouteAction);

    const [dash, saved] = await Promise.allSettled([api.dashboard(), api.savedRoutes()]);
    if (dash.status === 'fulfilled') {
      if (dash.value.user) store.setUser(dash.value.user);
      renderDashboard(dash.value);
    } else {
      qs(root, '#dash').innerHTML = `<p class="notice">Could not load the dashboard: ${esc((dash.reason as Error).message)}</p>`;
    }
    if (saved.status === 'fulfilled') {
      routes = saved.value.items;
      renderRoutes();
    } else {
      qs(root, '#routes').innerHTML = `<p class="notice">${esc((saved.reason as Error).message)}</p>`;
    }
  }

  async function onRouteAction(ev: Event) {
    const btn = (ev.target as HTMLElement).closest<HTMLButtonElement>('button[data-act]');
    const li = btn?.closest<HTMLLIElement>('li[data-id]');
    if (!btn || !li?.dataset.id) return;
    const id = li.dataset.id;
    const route = routes.find((r) => r.id === id);
    try {
      switch (btn.dataset.act) {
        case 'show':
          store.pendingRoute = await api.savedRoute(id);
          location.hash = '#/map';
          break;
        case 'trip': {
          const trip = await api.logTripFromSaved(id);
          toast(`Trip logged · ${grams(trip.co2SavedG)} CO₂ saved`, 'success');
          await load();
          break;
        }
        case 'rename': {
          const name = window.prompt('New name', route?.name ?? '')?.trim();
          if (!name) return;
          const updated = await api.renameRoute(id, name);
          routes = routes.map((r) => (r.id === id ? updated : r));
          renderRoutes();
          break;
        }
        case 'delete':
          if (!window.confirm(`Delete “${route?.name ?? 'this route'}”?`)) return;
          await api.deleteRoute(id);
          routes = routes.filter((r) => r.id !== id);
          renderRoutes();
          toast('Route deleted', 'success');
          break;
      }
    } catch (err) {
      toast(err instanceof ApiError ? err.message : 'Action failed', 'error');
    }
  }

  return {
    onShow() {
      if (!store.isLoggedIn) {
        location.hash = '#/login';
        return;
      }
      void load();
    },
  };
}
