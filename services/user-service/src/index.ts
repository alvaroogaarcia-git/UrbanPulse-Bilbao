import { createApp } from './app.js';
import { config } from './config.js';
import { closeDb } from './db/pool.js';

const { PORT } = config(); // fails fast on invalid environment
const server = createApp().listen(PORT, () => {
  console.log(`[user-service] listening on :${PORT}`);
});

for (const signal of ['SIGINT', 'SIGTERM'] as const) {
  process.on(signal, () => {
    console.log(`[user-service] ${signal} received, shutting down`);
    server.close(() => {
      closeDb().finally(() => process.exit(0));
    });
  });
}
