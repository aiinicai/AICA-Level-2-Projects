import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // The default folder name "assets" would clash with the app's own /assets page.
  build: { assetsDir: 'static' },
  // While developing, requests to /api go to the Node server.
  server: { port: 5173, proxy: { '/api': 'http://localhost:3001', '/demo-files': 'http://localhost:3001' } },
});
