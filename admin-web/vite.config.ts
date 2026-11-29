import { fileURLToPath, URL } from 'node:url';
import { defineConfig, loadEnv } from 'vite';
import vue from '@vitejs/plugin-vue';
import UnoCSS from 'unocss/vite';

export default defineConfig(({ mode, command }) => {
  const env = loadEnv(mode, process.cwd(), '');
  const target = env.ADMIN_API_TARGET || 'http://127.0.0.1:8000';
  return {
    base: command === 'serve' ? '/' : '/static/app/',
    plugins: [vue(), UnoCSS()],
    build: {
      outDir: fileURLToPath(new URL('../src/dzmm_bot/admin/static/app', import.meta.url)),
      emptyOutDir: true,
      rollupOptions: { output: { manualChunks(id) {
        const path = id.replaceAll('\\', '/');
        if (path.includes('/node_modules/') && path.includes('/zrender/')) return 'chart-renderer';
        if (path.includes('/node_modules/') && path.includes('/echarts/')) return 'chart-core';
      } } },
    },
    server: {
      proxy: {
        '/api': { target, changeOrigin: true },
        '/login-console': { target, changeOrigin: true, ws: true },
        // The legacy page and its assets are available during local development too.
        '/legacy': { target, changeOrigin: true },
        '/static': { target, changeOrigin: true },
      },
    },
  };
});
