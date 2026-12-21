import { ApiError, api } from '../api/client';
import type { Dashboard, SavedRoute, TravelMode } from '../api/types';
import { dateTime, esc, exposureClass, grams, km, LEVEL_LABEL, MODE_LABEL, minutes, qs, time, toast } from '../format';
import { t } from '../i18n';
import { store } from '../state/store';

export function createProfileView(root: HTMLElement) {
  let routes: SavedRoute[] = [];

  function renderDashboard(d: Dashboard) {
    const s = d.stats;
    const aq = d.airQuality;
    const degraded = d.degraded.length
      ? `<p class="notice">${t('profile.degraded', { list: d.degraded.map(esc).join(', ') })}</p>`
      : '';
    qs(root, '#dash').innerHTML = `
      ${degraded}
      <div class="kpis">
        <div class="kpi accent"><span>${t('profile.co2')}</span><strong>${s ? `${s.co2SavedKg.toFixed(2)} kg` : '—'}</strong></div>
        <div class="kpi"><span>${t('profile.distance')}</span><strong>${s ? `${s.distanceKm} km` : '—'}</strong></div>
        <div class="kpi"><span>${t('profile.tripsKpi')}</span><strong>${s ? s.trips : '—'}</strong></div>
        <div class="kpi"><span>${t('profile.avgExposure')}</span><strong><span class="exp exp-${exposureClass(s?.avgExposureIndex ?? null)}">${s?.avgExposureIndex ?? t('common.na')}</span></strong></div>
      </div>
      <div class="city">
        <div><span>${t('profile.airNow')}</span><strong>${aq?.worstStation ? `<span class="badge level-${aq.worstStation.level}">${LEVEL_LABEL[aq.worstStation.level]}</span>` : '—'}</strong>
          <small>${aq ? `${t('profile.airDetail', { no2: aq.avgNo2 ?? '—', pm10: aq.avgPm10 ?? '—', time: time(aq.referenceHour) })}${aq.source === 'mock' ? ` · ${t('common.demoData')}` : ''}` : t('common.unavailable')}</small></div>
        <div><span>${t('profile.bikesNow')}</span><strong>${d.bikes ? d.bikes.bikesAvailable : '—'}</strong>
          <small>${d.bikes ? t('profile.bikesDetail', { n: d.bikes.stationsOnline, e: d.bikes.ebikesAvailable }) : t('common.unavailable')}</small></div>
      </div>
      ${
        s && Object.keys(s.byMode).length
          ? `<p class="by-mode">${Object.entries(s.byMode)
              .map(([m, v]) => `<span>${t('profile.byMode', { mode: MODE_LABEL[m as TravelMode] ?? esc(m), trips: v.trips, km: v.distanceKm })}</span>`)
              .join('')}</p>`
          : ''
      }`;

    const trips = d.recentTrips ?? [];
    qs(root, '#trips').innerHTML = trips.length
      ? `<table class="table">
          <thead><tr><th>${t('profile.when')}</th><th>${t('m.mode')}</th><th>${t('m.distance')}</th><th>${t('m.exposure')}</th><th>${t('m.co2')}</th></tr></thead>
          <tbody>${trips
            .map(
              (trip) => `<tr><td>${dateTime(trip.travelledAt)}</td><td>${MODE_LABEL[trip.mode]}</td><td>${km(trip.distanceM)}</td>
                <td><span class="exp exp-${exposureClass(trip.exposureIndex)}">${trip.exposureIndex ?? t('common.na')}</span></td><td>${grams(trip.co2SavedG)}</td></tr>`,
            )
            .join('')}</tbody></table>`
      : `<p class="empty">${t('profile.noTrips')}</p>`;
  }

  function renderRoutes() {
    qs(root, '#routes').innerHTML = routes.length
      ? `<ul class="saved">${routes
          .map(
            (r) => `
          <li data-id="${esc(r.id)}">
            <div>
              <strong>${esc(r.name)}</strong>
              <small>${MODE_LABEL[r.mode]} · ${km(r.distanceM)} · ${minutes(r.durationS)} · ${t('profile.exposure')}
                <span class="exp exp-${exposureClass(r.exposureIndex)}">${r.exposureIndex ?? t('common.na')}</span> · ${grams(r.co2SavedG)} CO₂</small>
            </div>
            <div class="actions">
              <button type="button" class="btn small" data-act="show">${t('profile.show')}</button>
              <button type="button" class="btn small ghost" data-act="trip">${t('profile.logTrip')}</button>
              <button type="button" class="btn small ghost" data-act="rename">${t('profile.rename')}</button>
              <button type="button" class="btn small danger" data-act="delete">${t('profile.delete')}</button>
            </div>
          </li>`,
          )
          .join('')}</ul>`
      : `<p class="empty">${t('profile.noRoutes')}</p>`;
  }

  function renderSettings() {
    const u = store.user;
    if (!u) return;
    qs(root, '#settings').innerHTML = `
      <form id="settings-form" class="stack">
        <label class="field"><span>${t('login.name')}</span><input name="displayName" maxlength="80" value="${esc(u.displayName)}" required /></label>
        <label class="field"><span>${t('profile.defaultMode')}</span>
          <select name="defaultMode">${(['walking', 'cycling', 'ebike'] as const)
            .map((m) => `<option value="${m}" ${u.defaultMode === m ? 'selected' : ''}>${MODE_LABEL[m]}</option>`)
            .join('')}</select></label>
        <label class="check"><input type="checkbox" name="consentHistory" ${u.consentHistory ? 'checked' : ''} />
          <span>${t('profile.keepHistory')}</span></label>
        <button class="btn" type="submit">${t('profile.saveSettings')}</button>
      </form>
      <div class="gdpr">
        <h3>${t('profile.yourData')}</h3>
        <p>${t('profile.signedInAs', { email: esc(u.email) })}</p>
        <p id="sign-in-methods" class="muted"></p>
        <button type="button" class="btn ghost" id="export-btn">${t('profile.export')}</button>
        <button type="button" class="btn danger" id="delete-btn">${t('profile.deleteAccount')}</button>
      </div>`;
    void api
      .signInMethods()
      .then((m) => {
        const names: Record<string, string> = { google: 'Google', github: 'GitHub', claude: 'Claude' };
        const list = [...(m.password ? [t('profile.password')] : []), ...m.providers.map((p) => names[p] ?? p)];
        qs(root, '#sign-in-methods').textContent = t('profile.methods', { list: list.join(', ') || '—' });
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
        toast(t('profile.settingsSaved'), 'success');
      } catch (err) {
        toast(err instanceof ApiError ? err.message : t('profile.settingsFailed'), 'error');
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
        toast(err instanceof ApiError ? err.message : t('profile.exportFailed'), 'error');
      }
    });

    qs(root, '#delete-btn').addEventListener('click', async () => {
      if (!window.confirm(t('profile.confirmDeleteAccount'))) return;
      try {
        await api.deleteMe();
        store.logout();
        toast(t('profile.accountDeleted'), 'success');
        location.hash = '#/map';
      } catch (err) {
        toast(err instanceof ApiError ? err.message : t('profile.deleteFailed'), 'error');
      }
    });
  }

  async function load() {
    root.innerHTML = `
      <h1>${t('profile.hello', { name: esc(store.user?.displayName ?? '') })}</h1>
      <section class="card"><h2>${t('profile.impact')}</h2><div id="dash"><p class="empty">${t('common.loading')}</p></div></section>
      <div class="grid-2">
        <section class="card"><h2>${t('profile.saved')}</h2><div id="routes"><p class="empty">${t('common.loading')}</p></div></section>
        <section class="card"><h2>${t('profile.trips')}</h2><div id="trips"><p class="empty">${t('common.loading')}</p></div></section>
      </div>
      <section class="card"><h2>${esc(t('profile.settings'))}</h2><div id="settings"></div></section>`;
    renderSettings();
    qs(root, '#routes').addEventListener('click', onRouteAction);

    const [dash, saved] = await Promise.allSettled([api.dashboard(), api.savedRoutes()]);
    if (dash.status === 'fulfilled') {
      if (dash.value.user) store.setUser(dash.value.user);
      renderDashboard(dash.value);
    } else {
      qs(root, '#dash').innerHTML = `<p class="notice">${t('profile.dashFailed', { err: esc((dash.reason as Error).message) })}</p>`;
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
          toast(t('route.tripLogged', { g: grams(trip.co2SavedG) }), 'success');
          await load();
          break;
        }
        case 'rename': {
          const name = window.prompt(t('profile.newName'), route?.name ?? '')?.trim();
          if (!name) return;
          const updated = await api.renameRoute(id, name);
          routes = routes.map((r) => (r.id === id ? updated : r));
          renderRoutes();
          break;
        }
        case 'delete':
          if (!window.confirm(t('profile.confirmDeleteRoute', { name: route?.name ?? t('profile.thisRoute') }))) return;
          await api.deleteRoute(id);
          routes = routes.filter((r) => r.id !== id);
          renderRoutes();
          toast(t('profile.routeDeleted'), 'success');
          break;
      }
    } catch (err) {
      toast(err instanceof ApiError ? err.message : t('common.actionFailed'), 'error');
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
