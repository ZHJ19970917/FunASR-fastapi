import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const apiOrigin = env.VITE_API_ORIGIN || 'http://localhost:8000'
  const wsOrigin = env.VITE_WS_ORIGIN || 'ws://localhost:8000'

  return {
    plugins: [vue()],
    server: {
      host: true,
      port: 5173,
      proxy: {
        '/api': { target: apiOrigin, changeOrigin: true },
        '/health': { target: apiOrigin, changeOrigin: true },
        '/ws': {
          target: wsOrigin.replace(/^ws/, 'http'),
          changeOrigin: true,
          ws: true,
        },
      },
    },
    build: {
      target: 'es2018',
      outDir: 'dist',
      assetsDir: 'assets',
      sourcemap: false,
    },
  }
})
