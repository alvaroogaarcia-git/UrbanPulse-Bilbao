import { Router, type Response } from 'express';
import { config } from '../config.js';
import { AppError } from '../errors.js';
import { asyncHandler } from '../middleware/http.js';
import { parseCookies, verifyState } from '../oauth/flow.js';
import * as oauth from '../oauth/oauthService.js';
import { enabledProviders, isProviderId, PROVIDERS } from '../oauth/providers.js';

export const oauthRouter = Router();

const spa = () => config().PUBLIC_BASE_URL.replace(/\/$/, '');
const cookiePath = '/api/auth/oauth';
const secure = () => spa().startsWith('https://');

function clearState(res: Response) {
  res.cookie(oauth.STATE_COOKIE, '', { httpOnly: true, sameSite: 'lax', secure: secure(), path: cookiePath, maxAge: 0 });
}

/** Back to the SPA; the token travels in the URL fragment, which is never sent to any server. */
function toSpa(res: Response, params: Record<string, string>) {
  res.redirect(302, `${spa()}/#/oauth?${new URLSearchParams(params).toString()}`);
}

oauthRouter.get('/providers', (_req, res) => {
  res.json({ providers: enabledProviders(config()) });
});

oauthRouter.get('/oauth/:provider/start', (req, res) => {
  const id = req.params.provider;
  if (!isProviderId(id)) throw new AppError(404, 'UNKNOWN_PROVIDER', `Unknown provider ${id}`);
  const { url, cookie } = oauth.start(id, req.query.consentHistory === 'true');
  // SameSite=Lax: the cookie comes back on the provider's top-level redirect to our callback.
  res.cookie(oauth.STATE_COOKIE, cookie, {
    httpOnly: true,
    sameSite: 'lax',
    secure: secure(),
    path: cookiePath,
    maxAge: oauth.STATE_TTL_MS,
  });
  res.redirect(302, url);
});

oauthRouter.get(
  '/oauth/:provider/callback',
  asyncHandler(async (req, res) => {
    const id = req.params.provider;
    const flow = verifyState(parseCookies(req.headers.cookie)[oauth.STATE_COOKIE], config().JWT_SECRET);
    clearState(res); // single use
    const q = req.query as Record<string, string | undefined>;
    const fail = (code: string) => toSpa(res, { error: code, provider: id });

    if (!isProviderId(id)) return fail('unknown_provider');
    if (q.error) return fail(q.error === 'access_denied' ? 'access_denied' : 'provider_error');
    if (!flow || flow.provider !== id || !q.state || q.state !== flow.state) return fail('invalid_state');
    const expectedIss = PROVIDERS[id].callbackIssuer;
    if (expectedIss && q.iss !== expectedIss) return fail('invalid_issuer'); // RFC 9207 (mix-up attacks)
    if (!q.code) return fail('missing_code');

    try {
      const profile = await oauth.fetchProfile(id, q.code, flow);
      const session = await oauth.signIn(id, profile, flow.consentHistory);
      toSpa(res, { token: session.accessToken, expiresIn: String(session.expiresIn), created: String(session.created) });
    } catch (err) {
      console.error(`[user-service] ${id} sign-in failed:`, (err as Error).message);
      fail(err instanceof AppError ? err.code.toLowerCase() : 'server_error');
    }
  }),
);
