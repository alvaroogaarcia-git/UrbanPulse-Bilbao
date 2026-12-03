/** Pure security helpers (unit-tested). */

const INTERNAL_PREFIXES = ['/api/mobility/internal', '/internal'];

/**
 * True when a request path targets an internal-only endpoint. The path is
 * percent-decoded, lower-cased and has duplicate slashes and dot segments
 * collapsed so that tricks like `/api/mobility//Internal` or
 * `/api/mobility/%69nternal` are blocked too.
 */
export function isInternalPath(rawPath: string): boolean {
  let p = rawPath;
  for (let i = 0; i < 3; i++) {
    try {
      const decoded = decodeURIComponent(p);
      if (decoded === p) break;
      p = decoded;
    } catch {
      return true; // malformed encoding: refuse
    }
  }
  const segments: string[] = [];
  for (const seg of p.toLowerCase().replace(/\\/g, '/').split('/')) {
    if (seg === '' || seg === '.') continue;
    if (seg === '..') segments.pop();
    else segments.push(seg);
  }
  const normalised = '/' + segments.join('/');
  return INTERNAL_PREFIXES.some((prefix) => normalised === prefix || normalised.startsWith(prefix + '/'));
}

/** Extract the token from an `Authorization: Bearer <token>` header. */
export function extractBearer(header: string | undefined): string | null {
  if (!header) return null;
  const match = /^Bearer\s+([A-Za-z0-9\-_]+\.[A-Za-z0-9\-_]+\.[A-Za-z0-9\-_]+)$/.exec(header.trim());
  return match ? match[1] : null;
}

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
export const isUuid = (v: unknown): v is string => typeof v === 'string' && UUID_RE.test(v);

/** Headers that clients must never be able to set themselves. */
export const TRUSTED_HEADERS = ['x-user-id', 'x-internal-key'] as const;
