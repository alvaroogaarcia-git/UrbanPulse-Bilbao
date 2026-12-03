import type { Request, Response } from 'express';
import { config } from '../config.js';

async function probe(url: string): Promise<'up' | 'down'> {
  try {
    const res = await fetch(url, { signal: AbortSignal.timeout(2000) });
    return res.ok ? 'up' : 'down';
  } catch {
    return 'down';
  }
}

/** GET /api/health — aggregated health of the gateway and both services. */
export async function health(_req: Request, res: Response) {
  const c = config();
  const [userService, mobilityService] = await Promise.all([
    probe(`${c.USER_SERVICE_URL}/health`),
    probe(`${c.MOBILITY_SERVICE_URL}/health`),
  ]);
  const ups = [userService, mobilityService].filter((s) => s === 'up').length;
  const status = ups === 2 ? 'ok' : ups === 0 ? 'down' : 'degraded';
  res.status(status === 'ok' ? 200 : 503).json({
    status,
    services: { userService, mobilityService },
    version: '0.1.0',
  });
}
