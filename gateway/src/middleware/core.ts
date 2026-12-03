import { randomUUID } from 'node:crypto';
import type { ErrorRequestHandler, NextFunction, Request, RequestHandler, Response } from 'express';
import jwt from 'jsonwebtoken';
import { config } from '../config.js';
import { TRUSTED_HEADERS, extractBearer, isInternalPath, isUuid } from '../security.js';

export class GatewayError extends Error {
  constructor(
    public readonly status: number,
    public readonly code: string,
    message: string,
  ) {
    super(message);
  }
}

export function sendError(req: Request, res: Response, status: number, code: string, message: string) {
  res.status(status).json({ code, message, requestId: req.header('x-request-id') ?? null });
}

/** X-Request-Id: reuse a sane client value or create one; propagate downstream and back. */
export const requestId: RequestHandler = (req, res, next) => {
  const incoming = req.header('x-request-id');
  const id = incoming && /^[\w\-]{8,64}$/.test(incoming) ? incoming : randomUUID();
  req.headers['x-request-id'] = id;
  res.setHeader('X-Request-Id', id);
  next();
};

/** Clients can never inject identity or internal credentials. */
export const stripTrustedHeaders: RequestHandler = (req, _res, next) => {
  for (const h of TRUSTED_HEADERS) delete req.headers[h];
  next();
};

/** Internal endpoints are never reachable through the gateway. */
export const blockInternal: RequestHandler = (req, res, next) => {
  if (isInternalPath(req.path)) {
    sendError(req, res, 404, 'NOT_FOUND', 'Not found');
    return;
  }
  next();
};

/** Verify the Bearer JWT and forward the identity as X-User-Id. */
export const requireAuth: RequestHandler = (req, res, next) => {
  const token = extractBearer(req.header('authorization'));
  if (!token) {
    sendError(req, res, 401, 'UNAUTHORIZED', 'Missing or malformed Authorization header');
    return;
  }
  const c = config();
  try {
    const payload = jwt.verify(token, c.JWT_SECRET, {
      algorithms: ['HS256'],
      issuer: c.JWT_ISSUER,
      audience: c.JWT_AUDIENCE,
    });
    const sub = typeof payload === 'string' ? undefined : payload.sub;
    if (!isUuid(sub)) {
      sendError(req, res, 401, 'INVALID_TOKEN', 'Token subject is not a valid user id');
      return;
    }
    req.headers['x-user-id'] = sub;
    next();
  } catch (err) {
    const expired = err instanceof jwt.TokenExpiredError;
    sendError(req, res, 401, expired ? 'TOKEN_EXPIRED' : 'INVALID_TOKEN', expired ? 'Token expired' : 'Invalid token');
  }
};

/** One access-log line per request. */
export const accessLog: RequestHandler = (req, res, next) => {
  const start = process.hrtime.bigint();
  res.on('finish', () => {
    const ms = Number(process.hrtime.bigint() - start) / 1e6;
    console.log(`${req.method} ${req.originalUrl} ${res.statusCode} ${ms.toFixed(1)}ms rid=${req.header('x-request-id')}`);
  });
  next();
};

export const notFound = (req: Request, res: Response, _next: NextFunction) => {
  sendError(req, res, 404, 'NOT_FOUND', `No route for ${req.method} ${req.path}`);
};

export const errorHandler: ErrorRequestHandler = (err, req, res, _next) => {
  if (res.headersSent) return;
  if (err instanceof GatewayError) {
    sendError(req, res, err.status, err.code, err.message);
    return;
  }
  console.error(`[gateway] ${req.method} ${req.originalUrl}`, err);
  sendError(req, res, 500, 'INTERNAL_ERROR', 'Unexpected gateway error');
};
