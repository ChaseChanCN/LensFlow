import { defineConfig, mergeConfig } from 'vite'
import base from './vite.config'

const target = process.env.LENSFLOW_ROADSHOW_API
if (!target || !/^http:\/\/127\.0\.0\.1:\d+$/.test(target)) {
  throw new Error('Roadshow browser verification requires an explicit isolated loopback API')
}
export default mergeConfig(base, defineConfig({
  // The repository's development .env points at localhost:8000. Never inherit
  // that address during isolated acceptance, even if the file is unchanged.
  define: { 'import.meta.env.VITE_API_BASE_URL': JSON.stringify('') },
  server: { host: '127.0.0.1', port: 5192, strictPort: true, proxy: { '/api': { target, changeOrigin: true } } },
}))
