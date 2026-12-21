import bcrypt from 'bcryptjs';
import jwt from 'jsonwebtoken';
import { config } from '../config.js';
import { db, UNIQUE_VIOLATION } from '../db/pool.js';
import { AppError } from '../errors.js';
import { toUser, type UserRow } from '../mappers.js';

const USER_COLUMNS = 'id, email, display_name, default_mode, consent_history, created_at';

// Real hash computed once, compared against for unknown emails so that login
// timing does not reveal whether an account exists.
let dummyHash: string | undefined;
const getDummyHash = () => (dummyHash ??= bcrypt.hashSync('urbanpulse-timing-equaliser', config().BCRYPT_ROUNDS));

export function signToken(user: { id: string; email: string }) {
  const c = config();
  const accessToken = jwt.sign({ email: user.email }, c.JWT_SECRET, {
    algorithm: 'HS256',
    subject: user.id,
    expiresIn: c.JWT_EXPIRES_IN_S,
    issuer: c.JWT_ISSUER,
    audience: c.JWT_AUDIENCE,
  });
  return { accessToken, tokenType: 'Bearer' as const, expiresIn: c.JWT_EXPIRES_IN_S };
}

export async function register(input: {
  email: string;
  password: string;
  displayName: string;
  consentHistory: boolean;
}) {
  const hash = await bcrypt.hash(input.password, config().BCRYPT_ROUNDS);
  try {
    const { rows } = await db().query<UserRow>(
      `INSERT INTO app_user (email, password_hash, display_name, consent_history)
       VALUES ($1, $2, $3, $4) RETURNING ${USER_COLUMNS}`,
      [input.email, hash, input.displayName, input.consentHistory],
    );
    const user = toUser(rows[0]);
    return { ...signToken(user), user };
  } catch (err) {
    if ((err as { code?: string }).code === UNIQUE_VIOLATION) {
      throw new AppError(409, 'EMAIL_TAKEN', 'This email is already registered');
    }
    throw err;
  }
}

export async function login(email: string, password: string) {
  const { rows } = await db().query<UserRow & { password_hash: string }>(
    `SELECT ${USER_COLUMNS}, password_hash FROM app_user WHERE email = $1`,
    [email],
  );
  const row = rows[0] as (UserRow & { password_hash: string | null }) | undefined;
  // Accounts created by social sign-in have no password: compare against the dummy hash (always fails).
  const ok = await bcrypt.compare(password, row?.password_hash ?? getDummyHash());
  if (!row || !row.password_hash || !ok) {
    throw new AppError(401, 'INVALID_CREDENTIALS', 'Invalid email or password');
  }
  const user = toUser(row);
  return { ...signToken(user), user };
}
