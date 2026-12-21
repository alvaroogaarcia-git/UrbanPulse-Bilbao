/** Idempotent upgrades for databases created before social sign-in (init SQL runs only on an empty volume). */
import { db } from './pool.js';

export async function ensureSchema() {
  await db().query(`
    ALTER TABLE app_user ALTER COLUMN password_hash DROP NOT NULL;
    CREATE TABLE IF NOT EXISTS user_identity (
      provider      varchar(20)  NOT NULL CHECK (provider IN ('google','github','claude')),
      subject       varchar(255) NOT NULL,
      user_id       uuid         NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
      email         varchar(254),
      created_at    timestamptz  NOT NULL DEFAULT now(),
      last_login_at timestamptz,
      PRIMARY KEY (provider, subject),
      UNIQUE (user_id, provider)
    );
    CREATE INDEX IF NOT EXISTS ix_user_identity_user ON user_identity(user_id);
  `);
}
