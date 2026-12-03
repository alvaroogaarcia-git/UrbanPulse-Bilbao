import { config } from '../config.js';

export class DownstreamError extends Error {
  constructor(
    public readonly service: string,
    public readonly status: number | null,
    message: string,
  ) {
    super(message);
  }
}

/** GET JSON from a downstream service with timeout and header propagation. */
export async function getJson<T>(service: string, url: string, headers: Record<string, string>): Promise<T> {
  let res: Response;
  try {
    res = await fetch(url, {
      headers: { Accept: 'application/json', ...headers },
      signal: AbortSignal.timeout(config().DOWNSTREAM_TIMEOUT_MS),
    });
  } catch (err) {
    throw new DownstreamError(service, null, `${service} unreachable: ${(err as Error).message}`);
  }
  if (!res.ok) {
    throw new DownstreamError(service, res.status, `${service} answered HTTP ${res.status}`);
  }
  return (await res.json()) as T;
}
