import pg from 'pg';
import { config } from '../config.js';

type Pool = InstanceType<typeof pg.Pool>;

let pool: Pool | undefined;

export function db(): Pool {
  if (!pool) {
    pool = new pg.Pool({ connectionString: config().DATABASE_URL, max: 10 });
    pool.on('error', (err: Error) => console.error('[pg] idle client error', err));
  }
  return pool;
}

export async function closeDb(): Promise<void> {
  if (pool) await pool.end();
}

/** PostgreSQL unique_violation */
export const UNIQUE_VIOLATION = '23505';
