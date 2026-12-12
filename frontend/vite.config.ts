import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

// The browser always calls /api on its own origin, and Vite proxies it to the backend.
// Locally the backend is on localhost:8000. Docker Compose sets this to http://backend:8000.
const apiTarget = process.env.VITE_API_PROXY_TARGET ?? 'http://localhost:8000'
// changeOrigin stays false: the backend's write check (app/core/origin.py) accepts an Origin that
// matches the request's own Host, which must be the address the browser used.
const proxy = { '/api': { target: apiTarget, changeOrigin: false } }

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { host: true, port: 5173, strictPort: true, proxy },
  preview: { host: true, port: 5173, strictPort: true, proxy },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
  },
})
