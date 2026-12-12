// Local acceptance only. HTTPS verification stays enabled; no public deployment.
import { mergeConfig } from 'vite'
import base from './vite.config.ts'

export default mergeConfig(base, {
  // API modules already include /api/v1; override local .env origin for this probe.
  define: { 'import.meta.env.VITE_API_BASE_URL': JSON.stringify('') },
  server: {
    host: '127.0.0.1',
    port: 5188,
    strictPort: true,
    proxy: {
      '/api': {
        target: 'https://lensflow.icu',
        changeOrigin: true,
        secure: true,
      },
    },
  },
})
