import { existsSync, readFileSync } from 'node:fs';
import path from 'node:path';
import express, { type NextFunction, type Request, type Response } from 'express';
import swaggerUi from 'swagger-ui-express';
import YAML from 'yaml';
import { config } from './config.js';
import { db } from './db/pool.js';
import { AppError } from './errors.js';
import { errorHandler } from './middleware/http.js';
import { authRouter } from './routes/auth.js';
import { oauthRouter } from './routes/oauth.js';
import { usersRouter } from './routes/users.js';

function loadOpenApi(): object | null {
  const candidates = [
    config().OPENAPI_PATH,
    path.resolve(process.cwd(), 'api/user-service.openapi.yaml'),
    path.resolve(process.cwd(), '../../api/user-service.openapi.yaml'),
  ].filter((p): p is string => Boolean(p));
  const file = candidates.find((p) => existsSync(p));
  return file ? (YAML.parse(readFileSync(file, 'utf8')) as object) : null;
}

export function createApp() {
  const app = express();
  app.disable('x-powered-by');
  app.set('trust proxy', true); // behind nginx + gateway: honour X-Forwarded-Proto for Secure cookies
  app.use(express.json({ limit: '100kb' }));

  app.get('/health', async (_req, res) => {
    try {
      await db().query('SELECT 1');
      res.json({ status: 'ok', db: 'up' });
    } catch {
      res.status(503).json({ status: 'degraded', db: 'down' });
    }
  });

  const spec = loadOpenApi();
  if (spec) {
    app.get('/openapi.json', (_req, res) => {
      res.json(spec);
    });
    app.use('/docs', swaggerUi.serve, swaggerUi.setup(spec));
  }

  app.use('/auth', authRouter);
  app.use('/auth', oauthRouter);
  app.use('/users', usersRouter);

  app.use((req: Request, _res: Response, next: NextFunction) => {
    next(new AppError(404, 'NOT_FOUND', `No route for ${req.method} ${req.path}`));
  });
  app.use(errorHandler);
  return app;
}
