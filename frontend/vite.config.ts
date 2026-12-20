import react from '@vitejs/plugin-react';
import { defineConfig, loadEnv } from 'vite';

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
    build: {
      // Source maps are not published; they would expose the original source.
      sourcemap: false,
      rolldownOptions: {
        output: {
          // Vendor code changes rarely, so separate chunks stay cached across deploys.
          codeSplitting: {
            groups: [
              {
                name: 'react',
                test: /node_modules[\\/](react|react-dom|react-router|scheduler)[\\/]/,
              },
              { name: 'mui', test: /node_modules[\\/](@mui|@emotion)[\\/]/ },
              { name: 'vendor', test: /node_modules[\\/]/ },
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
    },
  };
});
