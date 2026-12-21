/** OpenID Connect ID token validation against the provider's JWKS (no extra dependencies). */
import { createPublicKey, type KeyObject } from 'node:crypto';
import jwt from 'jsonwebtoken';

interface Jwk { kid?: string; alg?: string; kty: string; [k: string]: unknown }

const cache = new Map<string, { at: number; keys: Jwk[] }>();
const TTL_MS = 60 * 60 * 1000;

async function jwks(uri: string, force = false): Promise<Jwk[]> {
  const hit = cache.get(uri);
  if (hit && !force && Date.now() - hit.at < TTL_MS) return hit.keys;
  const res = await fetch(uri, { signal: AbortSignal.timeout(8000) });
  if (!res.ok) throw new Error(`JWKS ${uri} returned ${res.status}`);
  const keys = ((await res.json()) as { keys?: Jwk[] }).keys ?? [];
  cache.set(uri, { at: Date.now(), keys });
  return keys;
}

async function keyFor(uri: string, kid: string | undefined): Promise<KeyObject> {
  let keys = await jwks(uri);
  let jwk = keys.find((k) => k.kid === kid);
  if (!jwk) {
    keys = await jwks(uri, true); // provider rotated its keys
    jwk = keys.find((k) => k.kid === kid);
  }
  if (!jwk) throw new Error('No JWKS key matches the ID token kid');
  return createPublicKey({ key: jwk as never, format: 'jwk' });
}

export interface IdClaims {
  sub: string;
  email?: string;
  email_verified?: boolean | string;
  name?: string;
  nonce?: string;
}

/** Checks signature (allowed algorithms only), issuer, audience, expiry and nonce. */
export async function verifyIdToken(
  idToken: string,
  opts: { jwksUri: string; issuer: string | string[]; audience: string; algorithms: ('RS256' | 'ES256')[]; nonce: string },
): Promise<IdClaims> {
  const decoded = jwt.decode(idToken, { complete: true });
  if (!decoded || typeof decoded.payload === 'string') throw new Error('Malformed ID token');
  const alg = decoded.header.alg as 'RS256' | 'ES256';
  if (!opts.algorithms.includes(alg)) throw new Error(`Unexpected ID token algorithm ${alg}`);
  const key = await keyFor(opts.jwksUri, decoded.header.kid);
  const claims = jwt.verify(idToken, key, {
    algorithms: [alg],
    issuer: opts.issuer as string | [string, ...string[]],
    audience: opts.audience,
    clockTolerance: 30,
  }) as IdClaims;
  if (claims.nonce !== opts.nonce) throw new Error('ID token nonce mismatch');
  return claims;
}
