/** DB rows (snake_case, pg types) → API objects (camelCase). Pure functions. */

const num = (v: unknown): number | null => (v === null || v === undefined ? null : Number(v));
const iso = (v: unknown): string | null => (v instanceof Date ? v.toISOString() : v == null ? null : String(v));

export interface UserRow {
  id: string;
  email: string;
  display_name: string;
  default_mode: string;
  consent_history: boolean;
  created_at: Date;
}

export function toUser(r: UserRow) {
  return {
    id: r.id,
    email: r.email,
    displayName: r.display_name,
    defaultMode: r.default_mode,
    consentHistory: r.consent_history,
    createdAt: iso(r.created_at),
  };
}

export interface SavedRouteRow {
  id: string;
  name: string;
  mode: string;
  origin_label: string | null;
  origin_lat: number;
  origin_lon: number;
  dest_label: string | null;
  dest_lat: number;
  dest_lon: number;
  distance_m: number;
  duration_s: number;
  ascent_m: number;
  exposure_index: string | number | null;
  co2_saved_g: number;
  path_geojson: unknown;
  source_plan_id: string | null;
  created_at: Date;
}

export function toSavedRoute(r: SavedRouteRow, includePath = true) {
  return {
    id: r.id,
    name: r.name,
    mode: r.mode,
    originLabel: r.origin_label,
    origin: { lat: r.origin_lat, lon: r.origin_lon },
    destinationLabel: r.dest_label,
    destination: { lat: r.dest_lat, lon: r.dest_lon },
    distanceM: r.distance_m,
    durationS: r.duration_s,
    ascentM: r.ascent_m,
    exposureIndex: num(r.exposure_index),
    co2SavedG: r.co2_saved_g,
    ...(includePath ? { path: r.path_geojson } : {}),
    createdAt: iso(r.created_at),
  };
}

export interface TripRow {
  id: string;
  saved_route_id: string | null;
  source_plan_id: string | null;
  alt_index: number | null;
  mode: string;
  distance_m: number;
  exposure_index: string | number | null;
  co2_saved_g: number;
  travelled_at: Date;
}

export function toTrip(r: TripRow) {
  return {
    id: r.id,
    savedRouteId: r.saved_route_id,
    mode: r.mode,
    distanceM: r.distance_m,
    exposureIndex: num(r.exposure_index),
    co2SavedG: r.co2_saved_g,
    travelledAt: iso(r.travelled_at),
  };
}

export interface StatsTotalsRow {
  trips: string | number;
  distance_m: string | number;
  co2_g: string | number;
  avg_exposure: string | number | null;
}
export interface StatsModeRow {
  mode: string;
  trips: string | number;
  distance_m: string | number;
}

export function toStats(period: string, totals: StatsTotalsRow, byMode: StatsModeRow[]) {
  const round = (v: number, d: number) => Math.round(v * 10 ** d) / 10 ** d;
  const avg = num(totals.avg_exposure);
  return {
    period,
    trips: Number(totals.trips),
    distanceKm: round(Number(totals.distance_m) / 1000, 2),
    co2SavedKg: round(Number(totals.co2_g) / 1000, 3),
    avgExposureIndex: avg === null ? null : round(avg, 3),
    byMode: Object.fromEntries(
      byMode.map((m) => [m.mode, { trips: Number(m.trips), distanceKm: round(Number(m.distance_m) / 1000, 2) }]),
    ),
  };
}

/** Rolling windows used by GET /users/me/stats */
export const PERIOD_INTERVAL: Record<string, string | null> = {
  week: '7 days',
  month: '30 days',
  year: '365 days',
  all: null,
};

/** Drop elevation from GeoJSON LineString coordinates for storage. */
export function to2dLineString(geometry: { type: string; coordinates: number[][] }) {
  return { type: 'LineString', coordinates: geometry.coordinates.map((c) => [c[0], c[1]]) };
}
