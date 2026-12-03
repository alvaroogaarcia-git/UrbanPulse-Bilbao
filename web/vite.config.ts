import { defineConfig } from 'vite';

// `npm run dev` → http://localhost:5173 with /api proxied to the gateway.
export default defineConfig({
  server: {
    port: 5173,
    proxy: {
      '/api': { target: process.env.GATEWAY_URL ?? 'http://localhost:8080', changeOrigin: true },
    },
  },
  build: { target: 'es2022', sourcemap: true },
});
