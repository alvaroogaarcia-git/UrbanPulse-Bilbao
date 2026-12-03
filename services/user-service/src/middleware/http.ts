import type { ErrorRequestHandler, NextFunction, Request, RequestHandler, Response } from 'express';
import { ZodError, type ZodTypeAny, type z } from 'zod';
import { AppError } from '../errors.js';

declare global {
  // eslint-disable-next-line @typescript-eslint/no-namespace
  namespace Express {
    interface Request {
      userId?: string;
    }
  }
}

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** Identity injected by the API Gateway after JWT validation. */
export const requireUser: RequestHandler = (req, _res, next) => {
  const id = req.header('x-user-id');
  if (!id || !UUID_RE.test(id)) {
    next(new AppError(401, 'UNAUTHORIZED', 'Missing or invalid user identity'));
    return;
  }
  req.userId = id;
  next();
};

export function userIdOf(req: Request): string {
  if (!req.userId) throw new AppError(401, 'UNAUTHORIZED', 'Missing user identity');
  return req.userId;
}

/** Wrap async handlers so rejected promises reach the error handler (Express 4). */
export const asyncHandler =
  (fn: (req: Request, res: Response, next: NextFunction) => Promise<unknown>): RequestHandler =>
  (req, res, next) => {
    fn(req, res, next).catch(next);
  };

export function parse<T extends ZodTypeAny>(schema: T, data: unknown): z.infer<T> {
  return schema.parse(data);
}

export const errorHandler: ErrorRequestHandler = (err, req, res, _next) => {
  const requestId = req.header('x-request-id') ?? null;
  if (err instanceof AppError) {
    res.status(err.status).json({ code: err.code, message: err.message, details: err.details, requestId });
    return;
  }
  if (err instanceof ZodError) {
    res.status(400).json({
      code: 'VALIDATION_ERROR',
      message: 'Invalid request',
      details: err.issues.map((i) => ({ field: i.path.join('.'), issue: i.message })),
      requestId,
    });
    return;
  }
  if (err && typeof err === 'object' && 'type' in err && err.type === 'entity.parse.failed') {
    res.status(400).json({ code: 'INVALID_JSON', message: 'Malformed JSON body', requestId });
    return;
  }
  console.error(`[error] ${req.method} ${req.originalUrl}`, err);
  res.status(500).json({ code: 'INTERNAL_ERROR', message: 'Unexpected error', requestId });
};
