import { getAlternative } from '../clients/mobilityClient.js';
import { db } from '../db/pool.js';
import { AppError } from '../errors.js';
import { toTrip, type TripRow } from '../mappers.js';
import type { TripCreateBody } from '../schemas/index.js';
import { getSavedRouteRow } from './routeService.js';

async function assertConsent(userId: string) {
  const { rows } = await db().query<{ consent_history: boolean }>(
    'SELECT consent_history FROM app_user WHERE id = $1',
    [userId],
  );
  if (!rows[0]) throw new AppError(404, 'USER_NOT_FOUND', 'User not found');
  if (!rows[0].consent_history) {
    throw new AppError(
      403,
      'TRAVEL_HISTORY_DISABLED',
      'Travel history is disabled. Enable it in your profile (consentHistory) to log trips.',
    );
  }
}

export async function createTrip(userId: string, input: TripCreateBody, requestId?: string) {
  await assertConsent(userId);
  const travelledAt = input.travelledAt ?? new Date().toISOString();

  let values: [string | null, string | null, number | null, string, number, number | null, number];
  if ('savedRouteId' in input) {
    const r = await getSavedRouteRow(userId, input.savedRouteId);
    values = [r.id, r.source_plan_id, null, r.mode, r.distance_m, r.exposure_index === null ? null : Number(r.exposure_index), r.co2_saved_g];
  } else {
    const alt = await getAlternative(input.planId, input.altIndex, requestId);
    values = [null, alt.planId, alt.altIndex, alt.mode, Math.round(alt.distanceM), alt.exposure?.index ?? null, Math.round(alt.co2SavedG ?? 0)];
  }

  const { rows } = await db().query<TripRow>(
    `INSERT INTO trip (user_id, saved_route_id, source_plan_id, alt_index, mode, distance_m,
                       exposure_index, co2_saved_g, travelled_at)
     VALUES ($1, $2, $3, $4, $5::travel_mode, $6, $7, $8, $9::timestamptz)
     RETURNING *`,
    [userId, ...values, travelledAt],
  );
  return toTrip(rows[0]);
}

export async function listTrips(userId: string, q: { limit: number; offset: number; from?: string; to?: string }) {
  const where = `user_id = $1
     AND ($2::date IS NULL OR travelled_at >= $2::date)
     AND ($3::date IS NULL OR travelled_at <  $3::date + 1)`;
  const params = [userId, q.from ?? null, q.to ?? null];
  const total = await db().query<{ n: string }>(`SELECT count(*) AS n FROM trip WHERE ${where}`, params);
  const { rows } = await db().query<TripRow>(
    `SELECT * FROM trip WHERE ${where} ORDER BY travelled_at DESC LIMIT $4 OFFSET $5`,
    [...params, q.limit, q.offset],
  );
  return { total: Number(total.rows[0].n), items: rows.map(toTrip) };
}
