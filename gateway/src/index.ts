import { createApp } from './app.js';
import { config } from './config.js';

const { PORT, USER_SERVICE_URL, MOBILITY_SERVICE_URL } = config(); // fails fast on invalid environment
const server = createApp().listen(PORT, () => {
  console.log(`[gateway] listening on :${PORT} → users=${USER_SERVICE_URL} mobility=${MOBILITY_SERVICE_URL}`);
  console.log(`[gateway] Swagger UI: http://localhost:${PORT}/api/docs`);
});

for (const signal of ['SIGINT', 'SIGTERM'] as const) {
  process.on(signal, () => {
    console.log(`[gateway] ${signal} received, shutting down`);
    server.close(() => process.exit(0));
  });
}
