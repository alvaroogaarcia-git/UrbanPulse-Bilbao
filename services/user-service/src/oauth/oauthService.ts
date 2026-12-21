/** Social sign-in: authorization code (+PKCE) → identity → local account → UrbanPulse JWT. */
import { config } from '../config.js';
import { db } from '../db/pool.js';
import { AppError } from '../errors.js';
import { toUser, type UserRow } from '../mappers.js';
import { signToken } from '../services/authService.js';
import {
  buildAuthorizeUrl,
  decideAccount,
  displayNameFrom,
  pkceChallenge,
  placeholderEmail,
  randomToken,
  signState,
  type ExternalProfile,
  type FlowState,
} from './flow.js';
import { verifyIdToken } from './idToken.js';
import { credentials, PROVIDERS, redirectUri, type ProviderId } from './providers.js';

export const STATE_COOKIE = 'up_oauth';
export const STATE_TTL_MS = 10 * 60 * 1000;
const USER_COLUMNS = 'u.id, u.email, u.display_name, u.default_mode, u.consent_history, u.created_at';

function creds(id: ProviderId) {
  const c = credentials(config(), id);
  if (!c) throw new AppError(404, 'PROVIDER_DISABLED', `Sign-in with ${PROVIDERS[id].name} is not configured`);
  return c;
}

/** Step 1: build the provider URL and the signed state that the callback will check. */
export function start(id: ProviderId, consentHistory: boolean) {
  const p = PROVIDERS[id];
  const { clientId } = creds(id);
  const state: FlowState = {
    provider: id,
    state: randomToken(),
    nonce: randomToken(),
    verifier: randomToken(48), // 64 chars, within RFC 7636's 43–128
    consentHistory,
    exp: Date.now() + STATE_TTL_MS,
  };
  const url = buildAuthorizeUrl(p.authorizeUrl, {
    clientId,
    redirectUri: redirectUri(config(), id),
    scope: p.scope,
    state: state.state,
    nonce: p.oidc ? state.nonce : undefined,
    codeChallenge: p.pkce ? pkceChallenge(state.verifier) : undefined,
    extra: p.extraAuthorizeParams,
  });
  return { url, cookie: signState(state, config().JWT_SECRET) };
}

async function exchangeCode(id: ProviderId, code: string, verifier: string) {
  const p = PROVIDERS[id];
  const { clientId, clientSecret } = creds(id);
  // client_secret_post: every provider here accepts it (Claude does not accept HTTP Basic).
  const body = new URLSearchParams({
    grant_type: 'authorization_code',
    code,
    redirect_uri: redirectUri(config(), id),
    client_id: clientId,
    client_secret: clientSecret,
  });
  if (p.pkce) body.set('code_verifier', verifier);
  const res = await fetch(p.tokenUrl, {
    method: 'POST',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded', Accept: 'application/json' },
    body,
    signal: AbortSignal.timeout(10000),
  });
  const json = (await res.json().catch(() => ({}))) as Record<string, string>;
  if (!res.ok || json.error) {
    throw new AppError(502, 'OAUTH_TOKEN_FAILED', `${p.name} rejected the code: ${json.error ?? res.status}`);
  }
  return json;
}

async function githubProfile(accessToken: string): Promise<ExternalProfile> {
  const h = { Authorization: `Bearer ${accessToken}`, Accept: 'application/vnd.github+json', 'User-Agent': 'UrbanPulse' };
  const user = (await (await fetch('https://api.github.com/user', { headers: h })).json()) as {
    id?: number; name?: string | null; login?: string;
  };
  if (!user.id) throw new AppError(502, 'OAUTH_PROFILE_FAILED', 'GitHub did not return a profile');
  const emails = (await (await fetch('https://api.github.com/user/emails', { headers: h })).json().catch(() => [])) as {
    email: string; primary: boolean; verified: boolean;
  }[];
  const best = Array.isArray(emails) ? emails.find((e) => e.primary && e.verified) ?? emails.find((e) => e.verified) : undefined;
  return { subject: String(user.id), email: best?.email.toLowerCase() ?? null, emailVerified: Boolean(best), name: user.name || user.login || null };
}

/** Step 2: code → verified external profile. */
export async function fetchProfile(id: ProviderId, code: string, flow: FlowState): Promise<ExternalProfile> {
  const p = PROVIDERS[id];
  const tokens = await exchangeCode(id, code, flow.verifier);
  if (!p.oidc) return githubProfile(tokens.access_token);
  if (!tokens.id_token) throw new AppError(502, 'OAUTH_PROFILE_FAILED', `${p.name} returned no ID token`);
  try {
    const claims = await verifyIdToken(tokens.id_token, {
      jwksUri: p.oidc.jwksUri,
      issuer: p.oidc.issuer,
      audience: creds(id).clientId,
      algorithms: p.oidc.algorithms,
      nonce: flow.nonce,
    });
    return {
      subject: claims.sub,
      email: claims.email?.toLowerCase() ?? null,
      // Claude: true or absent (absent = unverified). Google: boolean.
      emailVerified: claims.email_verified === true || claims.email_verified === 'true',
      name: claims.name ?? null,
    };
  } catch (err) {
    throw new AppError(401, 'OAUTH_ID_TOKEN_INVALID', `Invalid ${p.name} ID token: ${(err as Error).message}`);
  }
}

/** Step 3: map the external identity to a local user (see decideAccount) and issue our JWT. */
export async function signIn(id: ProviderId, profile: ExternalProfile, consentHistory: boolean) {
  const client = await db().connect();
  try {
    await client.query('BEGIN');
    const ident = await client.query<{ user_id: string }>(
      'SELECT user_id FROM user_identity WHERE provider = $1 AND subject = $2',
      [id, profile.subject],
    );
    const owner = profile.email
      ? await client.query<{ id: string }>('SELECT id FROM app_user WHERE email = $1', [profile.email])
      : { rows: [] as { id: string }[] };
    const action = decideAccount(ident.rows[0]?.user_id ?? null, owner.rows[0]?.id ?? null, profile);

    let userId: string;
    switch (action.kind) {
      case 'existing-identity':
        userId = action.userId;
        await client.query('UPDATE user_identity SET email = $3, last_login_at = now() WHERE provider = $1 AND subject = $2', [
          id, profile.subject, profile.email,
        ]);
        break;
      case 'email-conflict':
        throw new AppError(409, 'EMAIL_NOT_VERIFIED',
          'An account with this email exists, but the provider did not verify the address. Sign in with your password.');
      case 'link-by-email':
      case 'create': {
        if (action.kind === 'create') {
          const email = profile.email && profile.emailVerified ? profile.email : placeholderEmail(id, profile.subject);
          const created = await client.query<{ id: string }>(
            `INSERT INTO app_user (email, password_hash, display_name, consent_history)
             VALUES ($1, NULL, $2, $3) RETURNING id`,
            [email, displayNameFrom(profile), consentHistory],
          );
          userId = created.rows[0].id;
        } else {
          userId = action.userId;
        }
        await client.query(
          `INSERT INTO user_identity (provider, subject, user_id, email, last_login_at)
           VALUES ($1, $2, $3, $4, now())`,
          [id, profile.subject, userId, profile.email],
        );
      }
    }
    const { rows } = await client.query<UserRow>(`SELECT ${USER_COLUMNS} FROM app_user u WHERE u.id = $1`, [userId]);
    await client.query('COMMIT');
    const user = toUser(rows[0]);
    return { ...signToken(user), user, created: action.kind === 'create' };
  } catch (err) {
    await client.query('ROLLBACK').catch(() => undefined);
    throw err;
  } finally {
    client.release();
  }
}

export async function signInMethods(userId: string) {
  const { rows } = await db().query<{ has_password: boolean; providers: string[] | null }>(
    `SELECT u.password_hash IS NOT NULL AS has_password,
            array_remove(array_agg(i.provider ORDER BY i.provider), NULL) AS providers
       FROM app_user u LEFT JOIN user_identity i ON i.user_id = u.id
      WHERE u.id = $1 GROUP BY u.id`,
    [userId],
  );
  return { password: rows[0]?.has_password ?? false, providers: rows[0]?.providers ?? [] };
}
