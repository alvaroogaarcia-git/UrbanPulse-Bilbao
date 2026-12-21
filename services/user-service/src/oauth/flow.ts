/** Pure helpers of the OAuth flow (unit-tested): PKCE, signed state, URLs, account decision. */
import { createHash, createHmac, randomBytes, timingSafeEqual } from 'node:crypto';

export const b64url = (buf: Buffer) => buf.toString('base64url');
export const randomToken = (bytes = 32) => b64url(randomBytes(bytes));

/** RFC 7636: BASE64URL(SHA256(code_verifier)) without padding. */
export const pkceChallenge = (verifier: string) => b64url(createHash('sha256').update(verifier).digest());

export interface FlowState {
  provider: string;
  state: string;
  nonce: string;
  verifier: string;
  consentHistory: boolean;
  exp: number; // epoch ms
}

/** Short-lived flow state kept in an HttpOnly cookie, HMAC-signed so it can't be forged. */
export function signState(s: FlowState, secret: string): string {
  const body = b64url(Buffer.from(JSON.stringify(s)));
  const sig = b64url(createHmac('sha256', secret).update(body).digest());
  return `${body}.${sig}`;
}

export function verifyState(cookie: string | undefined, secret: string, now = Date.now()): FlowState | null {
  if (!cookie) return null;
  const [body, sig] = cookie.split('.');
  if (!body || !sig) return null;
  const expected = createHmac('sha256', secret).update(body).digest();
  const given = Buffer.from(sig, 'base64url');
  if (given.length !== expected.length || !timingSafeEqual(given, expected)) return null;
  try {
    const s = JSON.parse(Buffer.from(body, 'base64url').toString('utf8')) as FlowState;
    return s.exp > now ? s : null;
  } catch {
    return null;
  }
}

export function buildAuthorizeUrl(
  base: string,
  p: { clientId: string; redirectUri: string; scope: string; state: string; nonce?: string; codeChallenge?: string; extra?: Record<string, string> },
): string {
  const u = new URL(base);
  const params: Record<string, string | undefined> = {
    response_type: 'code',
    client_id: p.clientId,
    redirect_uri: p.redirectUri,
    scope: p.scope,
    state: p.state,
    nonce: p.nonce,
    code_challenge: p.codeChallenge,
    code_challenge_method: p.codeChallenge ? 'S256' : undefined,
    ...p.extra,
  };
  for (const [k, v] of Object.entries(params)) if (v !== undefined) u.searchParams.set(k, v);
  return u.toString();
}

export function parseCookies(header: string | undefined): Record<string, string> {
  const out: Record<string, string> = {};
  for (const part of (header ?? '').split(';')) {
    const i = part.indexOf('=');
    if (i > 0) out[part.slice(0, i).trim()] = decodeURIComponent(part.slice(i + 1).trim());
  }
  return out;
}

export interface ExternalProfile {
  subject: string;
  email: string | null;
  emailVerified: boolean;
  name: string | null;
}

export type AccountAction =
  | { kind: 'existing-identity'; userId: string }
  | { kind: 'link-by-email'; userId: string }
  | { kind: 'create' }
  | { kind: 'email-conflict' };

/**
 * Which local account a social sign-in maps to:
 * 1. the provider identity was seen before → that user;
 * 2. a user has the same email and the provider verified it → link the identity;
 * 3. the email belongs to someone but is NOT verified → refuse (account takeover risk);
 * 4. otherwise create a new user.
 */
export function decideAccount(
  identityUserId: string | null,
  emailOwnerId: string | null,
  profile: Pick<ExternalProfile, 'email' | 'emailVerified'>,
): AccountAction {
  if (identityUserId) return { kind: 'existing-identity', userId: identityUserId };
  if (emailOwnerId && profile.email && profile.emailVerified) return { kind: 'link-by-email', userId: emailOwnerId };
  if (emailOwnerId) return { kind: 'email-conflict' };
  return { kind: 'create' };
}

/** Accounts without a usable email (e.g. a GitHub user with no verified address) get a placeholder. */
export const placeholderEmail = (provider: string, subject: string) =>
  `${provider}-${createHash('sha256').update(subject).digest('hex').slice(0, 16)}@users.urbanpulse.invalid`;

export function displayNameFrom(profile: ExternalProfile): string {
  const n = profile.name?.trim() || profile.email?.split('@')[0] || 'UrbanPulse user';
  return n.slice(0, 80);
}
