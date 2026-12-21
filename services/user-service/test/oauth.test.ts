import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { test } from 'node:test';
import {
  buildAuthorizeUrl,
  decideAccount,
  parseCookies,
  pkceChallenge,
  placeholderEmail,
  signState,
  verifyState,
  type FlowState,
} from '../src/oauth/flow.js';
import { enabledProviders, redirectUri } from '../src/oauth/providers.js';
import type { Config } from '../src/config.js';

const SECRET = 'x'.repeat(40);
const flow = (over: Partial<FlowState> = {}): FlowState => ({
  provider: 'google', state: 's', nonce: 'n', verifier: 'v'.repeat(64), consentHistory: true,
  exp: Date.now() + 60_000, ...over,
});

test('PKCE S256 matches RFC 7636 appendix B', () => {
  assert.equal(pkceChallenge('dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk'), 'E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM');
});

test('signed state round-trips and rejects tampering and expiry', () => {
  const c = signState(flow(), SECRET);
  assert.equal(verifyState(c, SECRET)?.nonce, 'n');
  const [body, sig] = c.split('.');
  const forged = Buffer.from(JSON.stringify(flow({ provider: 'claude' }))).toString('base64url');
  assert.equal(verifyState(`${forged}.${sig}`, SECRET), null);
  assert.equal(verifyState(`${body}.${sig}`, 'y'.repeat(40)), null);
  assert.equal(verifyState(signState(flow({ exp: Date.now() - 1 }), SECRET), SECRET), null);
  assert.equal(verifyState(undefined, SECRET), null);
  assert.equal(verifyState('garbage', SECRET), null);
});

test('authorize URL carries PKCE and nonce only when given', () => {
  const u = new URL(buildAuthorizeUrl('https://auth.claude.com/oauth/authorize', {
    clientId: 'cid', redirectUri: 'http://localhost:5173/api/auth/oauth/claude/callback', scope: 'openid email profile',
    state: 'st', nonce: 'no', codeChallenge: 'cc',
  }));
  assert.equal(u.searchParams.get('response_type'), 'code');
  assert.equal(u.searchParams.get('code_challenge_method'), 'S256');
  assert.equal(u.searchParams.get('nonce'), 'no');
  const g = new URL(buildAuthorizeUrl('https://github.com/login/oauth/authorize', {
    clientId: 'cid', redirectUri: 'r', scope: 'read:user', state: 'st',
  }));
  assert.equal(g.searchParams.has('code_challenge'), false);
  assert.equal(g.searchParams.has('nonce'), false);
});

test('account decision: identity > verified email link > conflict > create', () => {
  assert.deepEqual(decideAccount('u1', 'u2', { email: 'a@b.c', emailVerified: false }), { kind: 'existing-identity', userId: 'u1' });
  assert.deepEqual(decideAccount(null, 'u2', { email: 'a@b.c', emailVerified: true }), { kind: 'link-by-email', userId: 'u2' });
  assert.deepEqual(decideAccount(null, 'u2', { email: 'a@b.c', emailVerified: false }), { kind: 'email-conflict' });
  assert.deepEqual(decideAccount(null, null, { email: null, emailVerified: false }), { kind: 'create' });
});

test('helpers: cookies, placeholder email, providers, redirect URI', () => {
  assert.deepEqual(parseCookies('a=1; up_oauth=x.y%3D'), { a: '1', up_oauth: 'x.y=' });
  const e = placeholderEmail('github', '42');
  assert.match(e, /^github-[0-9a-f]{16}@users\.urbanpulse\.invalid$/);
  assert.equal(e, placeholderEmail('github', '42'));
  const cfg = { PUBLIC_BASE_URL: 'https://up.example.org/', GOOGLE_CLIENT_ID: 'g', GOOGLE_CLIENT_SECRET: 's',
    GITHUB_CLIENT_ID: '', GITHUB_CLIENT_SECRET: '', CLAUDE_CLIENT_ID: 'c', CLAUDE_CLIENT_SECRET: '' } as Config;
  assert.deepEqual(enabledProviders(cfg).map((p) => p.id), ['google']);
  assert.equal(redirectUri(cfg, 'claude'), 'https://up.example.org/api/auth/oauth/claude/callback');
  assert.ok(createHash);
});
