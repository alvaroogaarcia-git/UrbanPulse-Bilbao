import type { Request, Response } from 'express';
import { DownstreamError, getJson } from '../clients/http.js';
import { config } from '../config.js';
import { sendError } from '../middleware/core.js';

type Block = 'user' | 'stats' | 'recentTrips' | 'airQuality' | 'bikes';

/**
 * GET /api/dashboard — orchestration endpoint.
 * Fans out in parallel to both services; a failing block becomes null and is
 * listed in `degraded` instead of failing the whole response.
 */
export async function dashboard(req: Request, res: Response) {
  const c = config();
  const headers = {
    'X-User-Id': req.header('x-user-id') ?? '',
    'X-Request-Id': req.header('x-request-id') ?? '',
  };
  const U = c.USER_SERVICE_URL;
  const M = c.MOBILITY_SERVICE_URL;

  const calls: Record<Block, Promise<unknown>> = {
    user: getJson('user-service', `${U}/users/me`, headers),
    stats: getJson('user-service', `${U}/users/me/stats?period=month`, headers),
    recentTrips: getJson<{ items: unknown[] }>('user-service', `${U}/users/me/trips?limit=5`, headers).then((p) => p.items),
    airQuality: getJson('mobility-service', `${M}/air-quality/summary`, { 'X-Request-Id': headers['X-Request-Id'] }),
    bikes: getJson('mobility-service', `${M}/bike-stations/summary`, { 'X-Request-Id': headers['X-Request-Id'] }),
  };

  const names = Object.keys(calls) as Block[];
  const settled = await Promise.allSettled(names.map((n) => calls[n]));

  const userResult = settled[names.indexOf('user')];
  if (userResult.status === 'rejected' && userResult.reason instanceof DownstreamError && userResult.reason.status === 404) {
    // Token is valid but the account was deleted
    sendError(req, res, 401, 'USER_NOT_FOUND', 'The account no longer exists');
    return;
  }

  const body: Record<string, unknown> = { generatedAt: new Date().toISOString(), degraded: [] as Block[] };
  settled.forEach((result, i) => {
    const name = names[i];
    if (result.status === 'fulfilled') {
      body[name] = result.value;
    } else {
      body[name] = null;
      (body.degraded as Block[]).push(name);
      console.warn(`[dashboard] ${name} degraded: ${(result.reason as Error).message}`);
    }
  });
  res.json(body);
}
