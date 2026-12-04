import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

export default defineConfig({
  plugins: [react()],
  test: {
    include: ['tests/*.test.jsx'],
    environment: 'jsdom',
  },
  server: {
    proxy: {
      '/api': {
        target: process.env.GATEWAY_URL || 'http://127.0.0.1:8002',
        rewrite: (path) => path.replace(/^\/api/, ''),
      },
    },
  },
});
