/** Social sign-in providers (OAuth 2.0 authorization code + PKCE; OIDC where available). */
import type { Config } from '../config.js';

export type ProviderId = 'google' | 'github' | 'claude';

export interface Provider {
  id: ProviderId;
  name: string;
  authorizeUrl: string;
  tokenUrl: string;
  scope: string;
  /** OpenID Connect: the identity comes from a signed ID token checked against the JWKS. */
  oidc?: { issuer: string | string[]; jwksUri: string; algorithms: ('RS256' | 'ES256')[] };
  /** RFC 9207: the provider returns `iss` on the callback, which must match. */
  callbackIssuer?: string;
  pkce: boolean;
  extraAuthorizeParams?: Record<string, string>;
}

export const PROVIDERS: Record<ProviderId, Provider> = {
  google: {
    id: 'google',
    name: 'Google',
    authorizeUrl: 'https://accounts.google.com/o/oauth2/v2/auth',
    tokenUrl: 'https://oauth2.googleapis.com/token',
    scope: 'openid email profile',
    oidc: {
      issuer: ['https://accounts.google.com', 'accounts.google.com'],
      jwksUri: 'https://www.googleapis.com/oauth2/v3/certs',
      algorithms: ['RS256'],
    },
    pkce: true,
    extraAuthorizeParams: { prompt: 'select_account' },
  },
  github: {
    // GitHub OAuth apps are OAuth 2.0 (no ID token): the profile comes from the REST API.
    id: 'github',
    name: 'GitHub',
    authorizeUrl: 'https://github.com/login/oauth/authorize',
    tokenUrl: 'https://github.com/login/oauth/access_token',
    scope: 'read:user user:email',
    pkce: false,
  },
  claude: {
    // Sign in with Claude (beta): OIDC + PKCE S256, confidential client with client_secret_post.
    id: 'claude',
    name: 'Claude',
    authorizeUrl: 'https://auth.claude.com/oauth/authorize',
    tokenUrl: 'https://auth.claude.com/v1/oauth/token',
    scope: 'openid email profile',
    oidc: {
      issuer: 'https://identity.anthropic.com/users',
      jwksUri: 'https://identity.anthropic.com/users/jwks.json',
      algorithms: ['ES256', 'RS256'],
    },
    callbackIssuer: 'https://identity.anthropic.com/users',
    pkce: true,
  },
};

export function credentials(c: Config, id: ProviderId): { clientId: string; clientSecret: string } | null {
  const pairs: Record<ProviderId, [string, string]> = {
    google: [c.GOOGLE_CLIENT_ID, c.GOOGLE_CLIENT_SECRET],
    github: [c.GITHUB_CLIENT_ID, c.GITHUB_CLIENT_SECRET],
    claude: [c.CLAUDE_CLIENT_ID, c.CLAUDE_CLIENT_SECRET],
  };
  const [clientId, clientSecret] = pairs[id];
  return clientId && clientSecret ? { clientId, clientSecret } : null;
}

export function enabledProviders(c: Config): { id: ProviderId; name: string }[] {
  return (Object.keys(PROVIDERS) as ProviderId[])
    .filter((id) => credentials(c, id))
    .map((id) => ({ id, name: PROVIDERS[id].name }));
}

export const isProviderId = (v: string): v is ProviderId => v in PROVIDERS;

export function redirectUri(c: Config, id: ProviderId): string {
  return `${c.PUBLIC_BASE_URL.replace(/\/$/, '')}/api/auth/oauth/${id}/callback`;
}
