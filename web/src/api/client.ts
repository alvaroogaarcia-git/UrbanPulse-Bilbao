/** Typed fetch wrapper for the API Gateway (async/await, JWT, error mapping). */
import { lang } from '../i18n';
import { store } from '../state/store';
import type {
  AqGrid,
  AqZoneCollection,
  AqMeasurement,
  AqStation,
  AuthProvider,
  AuthResponse,
  BikeStation,
  ChatMessage,
  ChatResponse,
  Dashboard,
  FeatureCollection,
  LatLon,
  LiveStation,
  Page,
  Place,
  Poi,
  PoiSearchResult,
  Priority,
  ProviderId,
  RouteAlert,
  RoutePlan,
  RoutePoi,
  SavedRoute,
  SignInMethods,
  TravelMode,
  Trip,
  User,
} from './types';

const BASE = (import.meta.env.VITE_API_BASE as string | undefined) ?? '';

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly code: string,
    message: string,
    public readonly details?: { field: string; issue: string }[],
  ) {
    super(message);
  }
}

async function request<T>(method: string, path: string, body?: unknown, tokenOverride?: string): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  const token = tokenOverride ?? store.token;
  if (token) headers.Authorization = `Bearer ${token}`;

  let res: Response;
  try {
    res = await fetch(`${BASE}/api${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, 'NETWORK_ERROR', 'Cannot reach the server. Is the stack running?');
  }

  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    if (res.status === 401 && token) {
      store.logout();
      if (location.hash !== '#/login') location.hash = '#/login';
    }
    throw new ApiError(
      res.status,
      data?.code ?? 'HTTP_ERROR',
      data?.message ?? `Request failed (${res.status})`,
      data?.details,
    );
  }
  return data as T;
}

const qs = (params: Record<string, string | number | undefined>) => {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined) p.set(k, String(v));
  const s = p.toString();
  return s ? `?${s}` : '';
};

export const api = {
  // auth
  register: (b: { email: string; password: string; displayName: string; acceptPrivacyPolicy: true; consentHistory: boolean }) =>
    request<AuthResponse>('POST', '/auth/register', b),
  login: (email: string, password: string) => request<AuthResponse>('POST', '/auth/login', { email, password }),

  // profile
  me: () => request<User>('GET', '/users/me'),
  /** Used right after a social sign-in, before the session is stored. */
  meWithToken: (token: string) => request<User>('GET', '/users/me', undefined, token),
  providers: () => request<{ providers: AuthProvider[] }>('GET', '/auth/providers'),
  /** Full-page navigation target: the server redirects to the provider. */
  oauthStartUrl: (provider: ProviderId, consentHistory: boolean) =>
    `${BASE}/api/auth/oauth/${provider}/start${qs({ consentHistory: String(consentHistory) })}`,
  signInMethods: () => request<SignInMethods>('GET', '/users/me/sign-in-methods'),
  updateMe: (patch: Partial<Pick<User, 'displayName' | 'defaultMode' | 'consentHistory'>>) =>
    request<User>('PATCH', '/users/me', patch),
  deleteMe: () => request<void>('DELETE', '/users/me'),
  exportMe: () => request<unknown>('GET', '/users/me/export'),
  dashboard: () => request<Dashboard>('GET', '/dashboard'),

  // saved routes & trips
  savedRoutes: (limit = 50, offset = 0) => request<Page<SavedRoute>>('GET', `/users/me/routes${qs({ limit, offset })}`),
  savedRoute: (id: string) => request<SavedRoute>('GET', `/users/me/routes/${id}`),
  saveRoute: (planId: string, altIndex: number, name: string) =>
    request<SavedRoute>('POST', '/users/me/routes', { planId, altIndex, name }),
  renameRoute: (id: string, name: string) => request<SavedRoute>('PATCH', `/users/me/routes/${id}`, { name }),
  deleteRoute: (id: string) => request<void>('DELETE', `/users/me/routes/${id}`),
  logTripFromPlan: (planId: string, altIndex: number) => request<Trip>('POST', '/users/me/trips', { planId, altIndex }),
  logTripFromSaved: (savedRouteId: string) => request<Trip>('POST', '/users/me/trips', { savedRouteId }),

  // mobility (public)
  bikeStations: () => request<FeatureCollection<BikeStation>>('GET', '/mobility/bike-stations'),
  aqStations: () => request<FeatureCollection<AqStation>>('GET', '/mobility/air-quality/stations'),
  aqHistory: (stationId: string) =>
    request<AqMeasurement[]>('GET', `/mobility/air-quality/stations/${encodeURIComponent(stationId)}/measurements`),
  aqGrid: (pollutant: 'NO2' | 'PM10') => request<AqGrid>('GET', `/mobility/air-quality/grid${qs({ pollutant })}`),
  aqZones: (pollutant: 'NO2' | 'PM10') => request<AqZoneCollection>('GET', `/mobility/air-quality/zones${qs({ pollutant })}`),
  pois: () => request<FeatureCollection<Poi>>('GET', `/mobility/pois${qs({ lang })}`),
  routePois: (planId: string, altIndex: number) =>
    request<RoutePoi[]>('GET', `/mobility/routes/plans/${planId}/alternatives/${altIndex}/pois${qs({ lang })}`),
  searchPois: (q: string, limit = 8) =>
    request<PoiSearchResult>('GET', `/mobility/pois/search${qs({ q, lang, limit })}`),
  routeAlerts: (routes: { id: string; name: string; coordinates: number[][] }[], stations?: LiveStation[]) =>
    request<RouteAlert[]>('POST', '/mobility/air-quality/route-alerts', { routes, stations }),
  demoSpike: () => request<{ station: string; no2: number; level: string }>('POST', '/mobility/events/demo-spike'),
  /** Server-Sent Events stream of air-quality updates */
  liveUrl: () => `${BASE}/api/mobility/events/air-quality`,
  /** Linked Data documents (dereferenceable IRIs) */
  ldUrl: (kind: 'bike-stations' | 'air-quality-stations' | 'pois' | 'dataset', id?: string, format: 'ttl' | 'jsonld' = 'ttl') =>
    `${BASE}/api/mobility/ld/${kind}${id ? `/${encodeURIComponent(id).replace(/%3A/gi, ':')}` : ''}?format=${format}`,
  graphqlUrl: () => `${BASE}/api/graphql`,
  docsUrl: () => `${BASE}/api/docs`,
  geocode: (q: string) => request<Place[]>('GET', `/mobility/geocode${qs({ q })}`),
  planRoute: (origin: LatLon, destination: LatLon, mode: TravelMode, priority: Priority) =>
    request<RoutePlan>('POST', '/mobility/routes/plans', { origin, destination, mode, priority }),

  // optional assistant
  chat: (messages: ChatMessage[], mode?: TravelMode) =>
    request<ChatResponse>('POST', '/assistant/chat', { messages, context: mode ? { mode } : undefined }),
};
