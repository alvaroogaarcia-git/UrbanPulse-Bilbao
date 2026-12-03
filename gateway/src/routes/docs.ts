import { existsSync } from 'node:fs';
import path from 'node:path';
import express, { type Router } from 'express';
import swaggerUi from 'swagger-ui-express';
import { config } from '../config.js';

const SPECS = [
  { file: 'gateway.openapi.yaml', name: 'Public API (Gateway)' },
  { file: 'user-service.openapi.yaml', name: 'User Core Service' },
  { file: 'mobility-service.openapi.yaml', name: 'Mobility & Analytics Service' },
];

function specsDir(): string | null {
  const candidates = [config().API_SPECS_DIR, path.resolve(process.cwd(), 'api'), path.resolve(process.cwd(), '../api')]
    .filter((p): p is string => Boolean(p));
  return candidates.find((d) => existsSync(path.join(d, SPECS[0].file))) ?? null;
}

/**
 * Unified Swagger UI:
 *   /api/specs/*.yaml — raw contracts (relative $refs between files resolve here)
 *   /api/docs         — Swagger UI with a selector for the three specs
 */
export function mountDocs(app: Router) {
  const dir = specsDir();
  if (!dir) {
    console.warn('[docs] OpenAPI specs not found; /api/docs disabled');
    return;
  }
  app.use('/api/specs', express.static(dir, { index: false }));
  app.use(
    '/api/docs',
    swaggerUi.serve,
    swaggerUi.setup(null, {
      explorer: true,
      customSiteTitle: 'UrbanPulse Bilbao — API',
      swaggerOptions: {
        urls: SPECS.map((s) => ({ url: `/api/specs/${s.file}`, name: s.name })),
        'urls.primaryName': SPECS[0].name,
      },
    }),
  );
}
