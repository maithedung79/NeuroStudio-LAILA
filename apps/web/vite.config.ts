import { defineConfig } from 'vite';

export default defineConfig({
  build: {
    outDir: '../../src/neurostudio/static',
    emptyOutDir: true,
    rollupOptions: { output: { manualChunks: { charts: ['recharts'], canvas: ['@xyflow/react'] } } },
  },
  server: {
    // Preserve Vite's Host so the API can compare it to the browser's actual Origin.
    proxy: { '/api': { target: 'http://127.0.0.1:8765', changeOrigin: false } },
  },
});
