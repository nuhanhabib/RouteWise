import { readFileSync } from 'node:fs';

import react from '@vitejs/plugin-react';
import { defineConfig, loadEnv } from 'vite';

interface VercelConfig {
  headers: { source: string; headers: { key: string; value: string }[] }[];
}

/**
 * The security headers Vercel serves in production, read from vercel.json so `vite
 * preview` (and the end-to-end tests that run against it) enforce exactly the same
 * Content-Security-Policy. Local HTTP cannot honour these two, so they are left out.
 */
function productionHeaders(): Record<string, string> {
  const config = JSON.parse(
    readFileSync(new URL('./vercel.json', import.meta.url), 'utf8'),
  ) as VercelConfig;
  const global = config.headers.find((rule) => rule.source === '/(.*)')?.headers ?? [];
  return Object.fromEntries(
    global
      .filter(({ key }) => key !== 'Strict-Transport-Security')
      .map(({ key, value }) => [key, value.replace('; upgrade-insecure-requests', '')]),
  );
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '');
  const apiTarget = env.VITE_API_PROXY_TARGET ?? 'http://localhost:8000';

  return {
    plugins: [react()],
    server: {
      host: true,
      port: 5173,
      // The SPA always calls /api on its own origin. In development Vite forwards those
      // calls to Django; in production Vercel rewrites do the same. Keeping the API
      // same-origin lets the refresh cookie stay SameSite=Strict.
      proxy: {
        '/api': { target: apiTarget, changeOrigin: false },
      },
    },
    // `vite preview` serves the production build; the end-to-end tests run against it.
    preview: {
      port: 4173,
      headers: productionHeaders(),
      proxy: {
        '/api': { target: apiTarget, changeOrigin: false },
      },
    },
    build: {
      // Source maps are not published; they would expose the original source.
      sourcemap: false,
      rolldownOptions: {
        output: {
          // Vendor code changes rarely, so separate chunks stay cached across deploys.
          codeSplitting: {
            groups: [
              // Higher priority wins when a module matches several groups. Core MUI
              // must claim its modules before the charts group, or the entry page would
              // depend on (and preload) the charts chunk.
              {
                name: 'react',
                priority: 40,
                test: /node_modules[\\/](react|react-dom|react-router|scheduler)[\\/]/,
              },
              {
                name: 'mui',
                priority: 30,
                test: /node_modules[\\/](@mui[\\/](material|system|utils|styled-engine|private-theming|core-downloads-tracker|icons-material)|@emotion)[\\/]/,
              },
              {
                // Charts are only needed on the analytics page, which loads on demand.
                name: 'charts',
                priority: 20,
                test: /node_modules[\\/](@mui[\\/](x-charts|x-charts-vendor|x-internals)|d3-[a-z-]+|internmap)[\\/]/,
              },
              { name: 'vendor', priority: 10, test: /node_modules[\\/]/ },
            ],
          },
        },
      },
    },
    test: {
      environment: 'jsdom',
      globals: true,
      setupFiles: ['./src/test/setup.ts'],
      css: false,
      restoreMocks: true,
      exclude: ['e2e/**', 'node_modules/**'],
    },
  };
});
