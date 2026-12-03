import { getAlternative } from '../clients/mobilityClient.js';
import { db } from '../db/pool.js';
import { notFound } from '../errors.js';
import { to2dLineString, toSavedRoute, type SavedRouteRow } from '../mappers.js';

export async function listSavedRoutes(userId: string, limit: number, offset: number) {
  const total = await db().query<{ n: string }>('SELECT count(*) AS n FROM saved_route WHERE user_id = $1', [userId]);
  const { rows } = await db().query<SavedRouteRow>(
    `SELECT * FROM saved_route WHERE user_id = $1 ORDER BY created_at DESC LIMIT $2 OFFSET $3`,
    [userId, limit, offset],
  );
  return { total: Number(total.rows[0].n), items: rows.map((r) => toSavedRoute(r)) };
}

export async function getSavedRouteRow(userId: string, routeId: string): Promise<SavedRouteRow> {
  const { rows } = await db().query<SavedRouteRow>('SELECT * FROM saved_route WHERE id = $1 AND user_id = $2', [
    routeId,
    userId,
  ]);
  if (!rows[0]) throw notFound('Saved route');
  return rows[0];
}

/** Save a plan alternative: metrics come from the Mobility service, never from the client. */
export async function createSavedRoute(
  userId: string,
  input: { planId: string; altIndex: number; name: string },
  requestId?: string,
) {
  const alt = await getAlternative(input.planId, input.altIndex, requestId);
  const { rows } = await db().query<SavedRouteRow>(
    `INSERT INTO saved_route (user_id, name, mode, origin_label, origin_lat, origin_lon,
                              dest_label, dest_lat, dest_lon, distance_m, duration_s, ascent_m,
                              exposure_index, co2_saved_g, path_geojson, source_plan_id)
     VALUES ($1, $2, $3::travel_mode, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15::jsonb, $16)
     RETURNING *`,
    [
      userId,
      input.name,
      alt.mode,
      alt.origin.label ?? null,
      alt.origin.lat,
      alt.origin.lon,
      alt.destination.label ?? null,
      alt.destination.lat,
      alt.destination.lon,
      Math.round(alt.distanceM),
      Math.round(alt.durationS),
      Math.round(alt.ascentM ?? 0),
      alt.exposure?.index ?? null,
      Math.round(alt.co2SavedG ?? 0),
      JSON.stringify(to2dLineString(alt.geometry)),
      alt.planId,
    ],
  );
  return toSavedRoute(rows[0]);
}

export async function renameSavedRoute(userId: string, routeId: string, name: string) {
  const { rows } = await db().query<SavedRouteRow>(
    'UPDATE saved_route SET name = $3 WHERE id = $1 AND user_id = $2 RETURNING *',
    [routeId, userId, name],
  );
  if (!rows[0]) throw notFound('Saved route');
  return toSavedRoute(rows[0]);
}

export async function deleteSavedRoute(userId: string, routeId: string) {
  const { rowCount } = await db().query('DELETE FROM saved_route WHERE id = $1 AND user_id = $2', [routeId, userId]);
  if (!rowCount) throw notFound('Saved route');
}
