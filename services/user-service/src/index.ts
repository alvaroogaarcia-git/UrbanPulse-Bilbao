import { createApp } from './app.js';
import { config } from './config.js';
import { closeDb } from './db/pool.js';

import { ensureSchema } from './db/schemaUpgrade.js';
import { enabledProviders } from './oauth/providers.js';

const cfg = config(); // fails fast on invalid environment
try {
  await ensureSchema();
} catch (err) {
  console.error('[user-service] schema upgrade failed', err);
  process.exit(1);
}
const social = enabledProviders(cfg).map((p) => p.name);
console.log(`[user-service] social sign-in: ${social.length ? social.join(', ') : 'none configured'}`);
const server = createApp().listen(cfg.PORT, () => {
  console.log(`[user-service] listening on :${cfg.PORT}`);
});

for (const signal of ['SIGINT', 'SIGTERM'] as const) {
  process.on(signal, () => {
    console.log(`[user-service] ${signal} received, shutting down`);
    server.close(() => {
      closeDb().finally(() => process.exit(0));
    });
  });
}
