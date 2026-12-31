import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  server: {
    host: '127.0.0.1',
    port: 3100,
    strictPort: true,
    proxy: {
      '/api/v1/yullo/auth': process.env.VITE_BACKEND_URL || 'http://127.0.0.1:8001',
      '/management': process.env.VITE_BACKEND_URL || 'http://127.0.0.1:8001',
      '/api/v1/yullo/site-analytics': process.env.VITE_BACKEND_URL || 'http://127.0.0.1:8001',
    },
  },
});
