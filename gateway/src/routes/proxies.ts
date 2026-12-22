import type { ServerResponse } from 'node:http';
import type { Socket } from 'node:net';
import type { RequestHandler } from 'express';
import { createProxyMiddleware } from 'http-proxy-middleware';
import { config } from '../config.js';

/**
 * Reverse proxies. When mounted with app.use('/api/xxx', proxy), Express strips
 * the mount path and http-proxy-middleware v3 forwards req.url, so the target
 * path below is the only rewrite needed:
 *   /api/auth/*      → user-service/auth/*
 *   /api/users/*     → user-service/users/*
 *   /api/mobility/*  → mobility-service/*
 *   /api/assistant/* → mobility-service/assistant/*
 *   /api/graphql     → mobility-service/graphql (exact path, query string kept)
 */
function proxy(
  service: string,
  target: string,
  pathRewrite?: (path: string) => string,
  timeoutMs?: number,
): RequestHandler {
  return createProxyMiddleware({
    target,
    ...(pathRewrite ? { pathRewrite } : {}),
    changeOrigin: true,
    xfwd: true,
    proxyTimeout: timeoutMs ?? config().PROXY_TIMEOUT_MS,
    timeout: timeoutMs ?? config().PROXY_TIMEOUT_MS,
    on: {
      error: (err, req, res) => {
        console.error(`[proxy:${service}] ${req.method} ${req.url}: ${err.message}`);
        const r = res as ServerResponse | Socket;
        if ('writeHead' in r && !r.headersSent) {
          r.writeHead(502, { 'Content-Type': 'application/json' });
          r.end(
            JSON.stringify({
              code: 'UPSTREAM_UNAVAILABLE',
              message: /timeout|timed out|ETIMEDOUT|ECONNRESET|socket hang up/i.test(err.message)
                ? `${service} took too long to answer`
                : `${service} is unavailable`,
              requestId: req.headers['x-request-id'] ?? null,
            }),
          );
        } else if ('destroy' in r) {
          r.destroy();
        }
      },
    },
  });
}

export function buildProxies() {
  const c = config();
  return {
    auth: proxy('user-service', `${c.USER_SERVICE_URL}/auth`),
    users: proxy('user-service', `${c.USER_SERVICE_URL}/users`),
    mobility: proxy('mobility-service', c.MOBILITY_SERVICE_URL),
    assistant: proxy('mobility-service', `${c.MOBILITY_SERVICE_URL}/assistant`, undefined, c.ASSISTANT_TIMEOUT_MS),
    // GraphQL lives at exactly /graphql: "/" → "/graphql", "/?query=…" → "/graphql?query=…"
    graphql: proxy('mobility-service', c.MOBILITY_SERVICE_URL, (path) => `/graphql${path.replace(/^\/(?=\?|$)/, '')}`),
  };
}
