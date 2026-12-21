/** Route planner form, result cards and route drawing. */
import * as L from 'leaflet';
import { ApiError, api } from '../api/client';
import type { LatLon, Place, Priority, RoutePlan, RoutePoi, SavedRoute, TravelMode } from '../api/types';
import { store } from '../state/store';
import { esc, exposureClass, grams, km, minutes, MODE_LABEL, qs, toast } from '../format';
import { POI_COLOR, POI_LABEL, poiPopup } from './layers';

type Which = 'origin' | 'destination';

const ROUTE_COLORS = ['#0f766e', '#7c3aed', '#ea580c'];

function pinIcon(letter: string, cls: string) {
  return L.divIcon({ className: `pin ${cls}`, html: `<span>${letter}</span>`, iconSize: [30, 30], iconAnchor: [15, 15] });
}

const PIN_SVG =
  '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path fill="currentColor" d="M12 2a7 7 0 0 0-7 7c0 5.2 7 13 7 13s7-7.8 7-13a7 7 0 0 0-7-7Zm0 9.5A2.5 2.5 0 1 1 12 6.5a2.5 2.5 0 0 1 0 5Z"/></svg>';

export const routeFormHtml = `
  <form id="route-form" class="card" novalidate>
    <h2>Plan a healthy route</h2>
    ${(['origin', 'destination'] as const)
      .map(
        (w) => `
      <label class="field">
        <span>${w === 'origin' ? 'From' : 'To'}</span>
        <div class="input-row">
          <input id="${w}" list="${w}-list" autocomplete="off" placeholder="${w === 'origin' ? 'e.g. Plaza Moyúa' : 'e.g. San Mamés'}" />
          <button type="button" class="icon-btn" data-pick="${w}" title="Pick ${w} on the map" aria-label="Pick ${w} on the map">${PIN_SVG}</button>
        </div>
        <datalist id="${w}-list"></datalist>
      </label>`,
      )
      .join('')}
    <fieldset class="segmented" aria-label="Travel mode">
      ${(['walking', 'cycling', 'ebike'] as const)
        .map(
          (m, i) => `<label><input type="radio" name="mode" value="${m}" ${i === 0 ? 'checked' : ''} /><span>${MODE_LABEL[m]}</span></label>`,
        )
        .join('')}
    </fieldset>
    <label class="field">
      <span>Priority</span>
      <select id="priority">
        <option value="balanced">Balanced</option>
        <option value="cleanest">Cleanest air</option>
        <option value="fastest">Fastest</option>
      </select>
    </label>
    <button class="btn primary" type="submit" id="plan-btn">Plan route</button>
    <p class="hint">Tip: click the map to set the origin, then the destination.</p>
  </form>
  <div id="route-results" aria-live="polite"></div>`;

export interface RoutePanel {
  showPlan(plan: RoutePlan): void;
  showSavedRoute(route: SavedRoute): void;
  setDefaultMode(mode: TravelMode): void;
}

export function createRoutePanel(root: HTMLElement, map: L.Map): RoutePanel {
  const form = qs<HTMLFormElement>(root, '#route-form');
  const results = qs(root, '#route-results');
  const planBtn = qs<HTMLButtonElement>(root, '#plan-btn');
  const routesLayer = L.layerGroup().addTo(map);
  const pinsLayer = L.layerGroup().addTo(map);
  const routePoiLayer = L.layerGroup().addTo(map);
  const poiCache = new Map<string, RoutePoi[]>();

  const points: Record<Which, LatLon | null> = { origin: null, destination: null };
  const suggestions: Record<Which, Map<string, Place>> = { origin: new Map(), destination: new Map() };
  let picking: Which | null = null;
  let currentPlan: RoutePlan | null = null;
  let polylines: L.Polyline[] = [];

  const input = (w: Which) => qs<HTMLInputElement>(root, `#${w}`);

  function setPoint(w: Which, p: LatLon) {
    points[w] = p;
    input(w).value = p.label ?? `${p.lat.toFixed(5)}, ${p.lon.toFixed(5)}`;
    drawPins();
  }

  function drawPins() {
    pinsLayer.clearLayers();
    if (points.origin) L.marker([points.origin.lat, points.origin.lon], { icon: pinIcon('A', 'pin-a') }).addTo(pinsLayer);
    if (points.destination)
      L.marker([points.destination.lat, points.destination.lon], { icon: pinIcon('B', 'pin-b') }).addTo(pinsLayer);
  }

  // ---- geocoding autocomplete (debounced) ----
  (['origin', 'destination'] as const).forEach((w) => {
    let timer: number | undefined;
    const el = input(w);
    el.addEventListener('input', () => {
      points[w] = null;
      const match = suggestions[w].get(el.value);
      if (match) {
        setPoint(w, { lat: match.lat, lon: match.lon, label: match.label });
        return;
      }
      window.clearTimeout(timer);
      if (el.value.trim().length < 3) return;
      timer = window.setTimeout(async () => {
        try {
          const places = await api.geocode(el.value.trim());
          suggestions[w] = new Map(places.map((p) => [p.label, p]));
          qs(root, `#${w}-list`).innerHTML = places.map((p) => `<option value="${esc(p.label)}"></option>`).join('');
        } catch {
          /* suggestions are best-effort */
        }
      }, 300);
    });
  });

  // ---- pick on map ----
  root.querySelectorAll<HTMLButtonElement>('[data-pick]').forEach((btn) =>
    btn.addEventListener('click', () => {
      picking = btn.dataset.pick as Which;
      map.getContainer().classList.add('picking');
      toast(`Click on the map to set the ${picking}`);
    }),
  );

  map.on('click', (e: L.LeafletMouseEvent) => {
    const which: Which | null = picking ?? (!points.origin ? 'origin' : !points.destination ? 'destination' : null);
    if (!which) return;
    setPoint(which, { lat: +e.latlng.lat.toFixed(6), lon: +e.latlng.lng.toFixed(6), label: null });
    picking = null;
    map.getContainer().classList.remove('picking');
  });

  async function resolve(w: Which): Promise<LatLon | null> {
    if (points[w]) return points[w];
    const text = input(w).value.trim();
    if (text.length < 3) return null;
    const [first] = await api.geocode(text);
    if (!first) return null;
    setPoint(w, { lat: first.lat, lon: first.lon, label: first.label });
    return points[w];
  }

  // ---- plan ----
  form.addEventListener('submit', async (ev) => {
    ev.preventDefault();
    planBtn.disabled = true;
    planBtn.textContent = 'Planning…';
    try {
      const [origin, destination] = await Promise.all([resolve('origin'), resolve('destination')]);
      if (!origin || !destination) {
        toast('Choose an origin and a destination (type a place or click the map)', 'error');
        return;
      }
      const mode = (new FormData(form).get('mode') as TravelMode) ?? 'walking';
      const priority = qs<HTMLSelectElement>(root, '#priority').value as Priority;
      showPlan(await api.planRoute(origin, destination, mode, priority));
    } catch (err) {
      toast(err instanceof ApiError ? err.message : 'Could not plan the route', 'error');
    } finally {
      planBtn.disabled = false;
      planBtn.textContent = 'Plan route';
    }
  });

  function highlight(index: number) {
    polylines.forEach((pl, i) => {
      pl.setStyle({ weight: i === index ? 8 : 5, opacity: i === index ? 0.95 : 0.55 });
      if (i === index) pl.bringToFront();
    });
    results.querySelectorAll('.route-card').forEach((c, i) => c.classList.toggle('selected', i === index));
    if (currentPlan) void showRoutePois(currentPlan.planId, index);
  }

  /** Points of interest (Wikidata) within 150 m of the selected alternative, in route order. */
  async function showRoutePois(planId: string, index: number) {
    const box = results.querySelector<HTMLElement>('#route-pois');
    if (!box) return;
    const key = `${planId}:${index}`;
    let list = poiCache.get(key);
    if (!list) {
      box.innerHTML = '<p class="hint">Looking for points of interest along the route…</p>';
      try {
        list = await api.routePois(planId, index);
        poiCache.set(key, list);
      } catch {
        box.innerHTML = '';
        return;
      }
    }
    if (currentPlan?.planId !== planId) return; // a newer plan replaced this one
    routePoiLayer.clearLayers();
    list.forEach((p, n) =>
      L.marker([p.lat, p.lon], {
        icon: L.divIcon({ className: 'poi-pin', html: `<span style="background:${POI_COLOR}">${n + 1}</span>`, iconSize: [22, 22], iconAnchor: [11, 11] }),
      })
        .bindPopup(poiPopup(p), { maxWidth: 260 })
        .addTo(routePoiLayer),
    );
    box.innerHTML = list.length
      ? `<h4>Along this route <small>· Wikidata</small></h4>
         <ol class="route-pois">${list
           .map((p, n) => `<li><button type="button" class="poi-chip" data-poi="${n}"><b>${n + 1}</b> ${esc(p.name)} <small>${POI_LABEL[p.category]} · ${p.distanceM} m</small></button></li>`)
           .join('')}</ol>`
      : '<p class="hint">No points of interest within 150 m of this route.</p>';
    box.querySelectorAll<HTMLButtonElement>('.poi-chip').forEach((b) =>
      b.addEventListener('click', () => {
        const p = list![Number(b.dataset.poi)];
        map.setView([p.lat, p.lon], Math.max(map.getZoom(), 16));
        L.popup({ maxWidth: 260 }).setLatLng([p.lat, p.lon]).setContent(poiPopup(p)).openOn(map);
      }),
    );
  }

  function showPlan(plan: RoutePlan) {
    currentPlan = plan;
    routesLayer.clearLayers();
    routePoiLayer.clearLayers();
    setPoint('origin', plan.origin);
    setPoint('destination', plan.destination);
    polylines = plan.alternatives.map((alt, i) =>
      L.polyline(
        alt.geometry.coordinates.map((c) => [c[1], c[0]] as [number, number]),
        { color: ROUTE_COLORS[i % ROUTE_COLORS.length], weight: 5, opacity: 0.6, dashArray: plan.routingSource === 'fallback' ? '8 6' : undefined },
      )
        .on('click', () => highlight(i))
        .addTo(routesLayer),
    );
    const bounds = L.latLngBounds(polylines.flatMap((p) => p.getLatLngs() as L.LatLng[]));
    if (bounds.isValid()) map.fitBounds(bounds, { padding: [40, 40] });

    const note =
      plan.routingSource === 'fallback'
        ? `<p class="notice">Approximate routes: the routing services are unreachable, so paths do not follow streets and elevation is unknown.</p>`
        : plan.routingSource === 'osrm'
          ? `<p class="hint">Street routes by OSRM (OpenStreetMap). Climb is not available: add an OpenRouteService key to include elevation.</p>`
          : '';
    results.innerHTML = `
      <div class="card">
        <h3>${plan.alternatives.length} option${plan.alternatives.length > 1 ? 's' : ''} · ${MODE_LABEL[plan.mode]}</h3>
        ${note}
        ${plan.alternatives
          .map((a, i) => {
            const ex = exposureClass(a.exposure.index);
            return `
          <article class="route-card" data-alt="${i}" tabindex="0">
            <header>
              <span class="swatch" style="background:${ROUTE_COLORS[i % ROUTE_COLORS.length]}"></span>
              <strong>Option ${i + 1}</strong>
              ${a.recommended ? '<span class="badge rec">Recommended</span>' : ''}
            </header>
            <dl class="metrics">
              <div><dt>Time</dt><dd>${minutes(a.durationS)}</dd></div>
              <div><dt>Distance</dt><dd>${km(a.distanceM)}</dd></div>
              <div><dt>Climb</dt><dd>${a.ascentM} m</dd></div>
              <div><dt>Exposure</dt><dd><span class="exp exp-${ex}" title="1.0 = WHO 2021 24-h guideline">${a.exposure.index ?? 'n/a'}</span></dd></div>
              <div><dt>CO₂ saved</dt><dd>${grams(a.co2SavedG)}</dd></div>
            </dl>
            <div class="actions">
              <button type="button" class="btn small" data-action="save" data-alt="${i}">Save</button>
              <button type="button" class="btn small ghost" data-action="trip" data-alt="${i}">I did this trip</button>
            </div>
          </article>`;
          })
          .join('')}
        <p class="hint">Exposure: mean NO₂/PM10 along the route relative to WHO 2021 guidelines (1.0 = at the guideline).</p>
        <div id="route-pois"></div>
      </div>`;
    const rec = plan.alternatives.findIndex((a) => a.recommended);
    highlight(rec >= 0 ? rec : 0);
  }

  // ---- card actions (event delegation) ----
  results.addEventListener('click', async (ev) => {
    const target = ev.target as HTMLElement;
    const card = target.closest<HTMLElement>('.route-card');
    if (card && !target.closest('button, form')) highlight(Number(card.dataset.alt));

    const btn = target.closest<HTMLButtonElement>('button[data-action]');
    if (!btn) return;
    if (!store.isLoggedIn) {
      toast('Log in to save routes and log trips', 'error');
      location.hash = '#/login';
      return;
    }
    const action = btn.dataset.action;
    try {
      if (action === 'save' && currentPlan) {
        const idx = Number(btn.dataset.alt);
        const o = currentPlan.origin.label ?? 'Origin';
        const d = currentPlan.destination.label ?? 'Destination';
        const actions = btn.parentElement as HTMLElement;
        actions.innerHTML = `
          <form class="inline-save" data-alt="${idx}">
            <input name="name" maxlength="100" required value="${esc(`${o.split(',')[0]} → ${d.split(',')[0]}`)}" aria-label="Route name" />
            <button class="btn small" type="submit">Save</button>
          </form>`;
        qs<HTMLInputElement>(actions, 'input').select();
      } else if (action === 'trip' && currentPlan) {
        btn.disabled = true;
        const trip = await api.logTripFromPlan(currentPlan.planId, Number(btn.dataset.alt));
        toast(`Trip logged · ${grams(trip.co2SavedG)} CO₂ saved`, 'success');
      } else if (action === 'trip-saved' && btn.dataset.route) {
        btn.disabled = true;
        const trip = await api.logTripFromSaved(btn.dataset.route);
        toast(`Trip logged · ${grams(trip.co2SavedG)} CO₂ saved`, 'success');
      }
    } catch (err) {
      btn.disabled = false;
      toast(err instanceof ApiError ? err.message : 'Action failed', 'error');
    }
  });

  results.addEventListener('submit', async (ev) => {
    const f = ev.target as HTMLFormElement;
    if (!f.classList.contains('inline-save') || !currentPlan) return;
    ev.preventDefault();
    const name = String(new FormData(f).get('name') ?? '').trim();
    if (!name) return;
    try {
      const saved = await api.saveRoute(currentPlan.planId, Number(f.dataset.alt), name);
      f.outerHTML = `<span class="saved-ok">Saved as “${esc(saved.name)}”</span>`;
      toast('Route saved to your profile', 'success');
    } catch (err) {
      toast(err instanceof ApiError ? err.message : 'Could not save the route', 'error');
    }
  });

  function showSavedRoute(r: SavedRoute) {
    currentPlan = null;
    routesLayer.clearLayers();
    routePoiLayer.clearLayers();
    setPoint('origin', { ...r.origin, label: r.originLabel });
    setPoint('destination', { ...r.destination, label: r.destinationLabel });
    if (r.path) {
      const pl = L.polyline(
        r.path.coordinates.map((c) => [c[1], c[0]] as [number, number]),
        { color: ROUTE_COLORS[0], weight: 7, opacity: 0.9 },
      ).addTo(routesLayer);
      polylines = [pl];
      map.fitBounds(pl.getBounds(), { padding: [40, 40] });
    }
    results.innerHTML = `
      <div class="card">
        <h3>Saved route</h3>
        <article class="route-card selected">
          <header><span class="swatch" style="background:${ROUTE_COLORS[0]}"></span><strong>${esc(r.name)}</strong></header>
          <dl class="metrics">
            <div><dt>Time</dt><dd>${minutes(r.durationS)}</dd></div>
            <div><dt>Distance</dt><dd>${km(r.distanceM)}</dd></div>
            <div><dt>Mode</dt><dd>${MODE_LABEL[r.mode]}</dd></div>
            <div><dt>Exposure</dt><dd><span class="exp exp-${exposureClass(r.exposureIndex)}">${r.exposureIndex ?? 'n/a'}</span></dd></div>
            <div><dt>CO₂ saved</dt><dd>${grams(r.co2SavedG)}</dd></div>
          </dl>
          <div class="actions">
            <button type="button" class="btn small" data-action="trip-saved" data-route="${esc(r.id)}">I did this trip</button>
          </div>
        </article>
        <p class="hint">Exposure was computed with the air quality at the time the route was planned.</p>
      </div>`;
  }

  return {
    showPlan,
    showSavedRoute,
    setDefaultMode(mode) {
      const radio = root.querySelector<HTMLInputElement>(`input[name="mode"][value="${mode}"]`);
      if (radio) radio.checked = true;
    },
  };
}
