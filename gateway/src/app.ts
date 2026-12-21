import cors from 'cors';
import express from 'express';
import { rateLimit } from 'express-rate-limit';
import { config } from './config.js';
import {
  accessLog,
  blockInternal,
  errorHandler,
  notFound,
  requestId,
  requireAuth,
  sendError,
  stripTrustedHeaders,
} from './middleware/core.js';
import { dashboard } from './routes/dashboard.js';
import { mountDocs } from './routes/docs.js';
import { health } from './routes/health.js';
import { buildProxies } from './routes/proxies.js';

function limiter(windowMs: number, limit: number) {
  return rateLimit({
    windowMs,
    limit,
    standardHeaders: 'draft-7',
    legacyHeaders: false,
    handler: (req, res) => sendError(req, res, 429, 'RATE_LIMITED', 'Too many requests, slow down'),
  });
}

export function createApp() {
  const c = config();
  const app = express();
  app.disable('x-powered-by');
  app.set('trust proxy', 1); // behind Caddy/nginx in production

  // ---- cross-cutting (order matters) ----
  app.use(requestId);
  app.use(accessLog);
  app.use(
    cors({
      origin: c.CORS_ORIGINS.split(',').map((o) => o.trim()).filter(Boolean),
      exposedHeaders: ['X-Request-Id', 'Location', 'RateLimit', 'RateLimit-Policy'],
    }),
  );
  app.use(stripTrustedHeaders);
  app.use(blockInternal); // before any proxy: /api/mobility/internal/* → 404

  // ---- gateway's own endpoints ----
  app.get('/api/health', health);
  mountDocs(app);

  // ---- rate limiting ----
  app.use('/api/auth', limiter(60_000, 20));
  app.use('/api/assistant', limiter(60_000, 10));
  app.use('/api', limiter(60_000, 300));

  // ---- orchestration ----
  app.get('/api/dashboard', requireAuth, (req, res, next) => {
    dashboard(req, res).catch(next);
  });

  // ---- proxies (no body parser before them: bodies are streamed) ----
  const p = buildProxies();
  app.use('/api/auth', p.auth);
  app.use('/api/users', requireAuth, p.users);
  app.use('/api/mobility', p.mobility);
  app.use('/api/assistant', requireAuth, p.assistant);
  app.use('/api/graphql', p.graphql);

  app.use(notFound);
  app.use(errorHandler);
  return app;
}
