import { config } from '../config.js';
import { AppError } from '../errors.js';

/** Shape of GET /internal/plans/{planId}/alternatives/{altIndex} (mobility-service contract) */
export interface AlternativeSnapshot {
  planId: string;
  altIndex: number;
  mode: 'walking' | 'cycling' | 'ebike';
  origin: { lat: number; lon: number; label?: string | null };
  destination: { lat: number; lon: number; label?: string | null };
  geometry: { type: 'LineString'; coordinates: number[][] };
  distanceM: number;
  durationS: number;
  ascentM: number;
  descentM: number;
  exposure: { no2AvgUgm3: number | null; pm10AvgUgm3: number | null; index: number | null };
  co2SavedG: number;
  score: number;
  recommended: boolean;
}

const TIMEOUT_MS = 4000;

/** Fetch authoritative route metrics — clients never send their own CO2 figures. */
export async function getAlternative(planId: string, altIndex: number, requestId?: string): Promise<AlternativeSnapshot> {
  const { MOBILITY_URL, INTERNAL_API_KEY } = config();
  const url = `${MOBILITY_URL}/internal/plans/${encodeURIComponent(planId)}/alternatives/${altIndex}`;
  let res: Response;
  try {
    res = await fetch(url, {
      headers: {
        'X-Internal-Key': INTERNAL_API_KEY,
        Accept: 'application/json',
        ...(requestId ? { 'X-Request-Id': requestId } : {}),
      },
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
  } catch (err) {
    throw new AppError(502, 'MOBILITY_UNAVAILABLE', `Mobility service unreachable: ${(err as Error).message}`);
  }
  if (res.status === 404) {
    throw new AppError(404, 'PLAN_NOT_FOUND', 'Route plan expired or alternative not found');
  }
  if (!res.ok) {
    throw new AppError(502, 'MOBILITY_ERROR', `Mobility service answered HTTP ${res.status}`);
  }
  return (await res.json()) as AlternativeSnapshot;
}
