import { db } from '../db/pool.js';
import { AppError } from '../errors.js';
import {
  PERIOD_INTERVAL,
  toSavedRoute,
  toStats,
  toTrip,
  toUser,
  type SavedRouteRow,
  type StatsModeRow,
  type StatsTotalsRow,
  type TripRow,
  type UserRow,
} from '../mappers.js';

const USER_COLUMNS = 'id, email, display_name, default_mode, consent_history, created_at';

export async function getUser(userId: string) {
  const { rows } = await db().query<UserRow>(`SELECT ${USER_COLUMNS} FROM app_user WHERE id = $1`, [userId]);
  if (!rows[0]) throw new AppError(404, 'USER_NOT_FOUND', 'User not found');
  return toUser(rows[0]);
}

export async function updateUser(
  userId: string,
  patch: { displayName?: string; defaultMode?: string; consentHistory?: boolean },
) {
  const { rows } = await db().query<UserRow>(
    `UPDATE app_user
        SET display_name    = COALESCE($2, display_name),
            default_mode    = COALESCE($3::travel_mode, default_mode),
            consent_history = COALESCE($4, consent_history),
            updated_at      = now()
      WHERE id = $1
      RETURNING ${USER_COLUMNS}`,
    [userId, patch.displayName ?? null, patch.defaultMode ?? null, patch.consentHistory ?? null],
  );
  if (!rows[0]) throw new AppError(404, 'USER_NOT_FOUND', 'User not found');
  return toUser(rows[0]);
}

/** GDPR art. 17 — saved routes and trips are removed by ON DELETE CASCADE. */
export async function deleteUser(userId: string) {
  const { rowCount } = await db().query('DELETE FROM app_user WHERE id = $1', [userId]);
  if (!rowCount) throw new AppError(404, 'USER_NOT_FOUND', 'User not found');
}

/** GDPR art. 20 — everything we store about the user, in one JSON document. */
export async function exportUser(userId: string) {
  const user = await getUser(userId);
  const routes = await db().query<SavedRouteRow>(
    'SELECT * FROM saved_route WHERE user_id = $1 ORDER BY created_at',
    [userId],
  );
  const trips = await db().query<TripRow>('SELECT * FROM trip WHERE user_id = $1 ORDER BY travelled_at', [userId]);
  const identities = await db().query<{ provider: string; email: string | null; created_at: Date; last_login_at: Date | null }>(
    'SELECT provider, email, created_at, last_login_at FROM user_identity WHERE user_id = $1 ORDER BY provider',
    [userId],
  );
  return {
    exportedAt: new Date().toISOString(),
    user,
    savedRoutes: routes.rows.map((r) => toSavedRoute(r)),
    trips: trips.rows.map(toTrip),
    linkedSignIns: identities.rows.map((i) => ({
      provider: i.provider,
      email: i.email,
      linkedAt: i.created_at.toISOString(),
      lastLoginAt: i.last_login_at?.toISOString() ?? null,
    })),
  };
}

export async function getStats(userId: string, period: string) {
  const interval = PERIOD_INTERVAL[period] ?? null;
  const where = 'user_id = $1 AND ($2::interval IS NULL OR travelled_at >= now() - $2::interval)';
  const totals = await db().query<StatsTotalsRow>(
    `SELECT count(*) AS trips,
            coalesce(sum(distance_m), 0)  AS distance_m,
            coalesce(sum(co2_saved_g), 0) AS co2_g,
            avg(exposure_index)           AS avg_exposure
       FROM trip WHERE ${where}`,
    [userId, interval],
  );
  const byMode = await db().query<StatsModeRow>(
    `SELECT mode::text AS mode, count(*) AS trips, coalesce(sum(distance_m), 0) AS distance_m
       FROM trip WHERE ${where} GROUP BY mode ORDER BY mode`,
    [userId, interval],
  );
  return toStats(period, totals.rows[0], byMode.rows);
}
