import path from 'node:path'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    // Don't watch the Python backend (its .venv and media trigger page reloads)
    watch: { ignored: ['**/backend/**'] },
    // LBRich API (FastAPI) — see backend/README
    proxy: {
      // LBRICH_API points the dev server at another backend (e.g. a throwaway test copy)
      '/api': process.env.LBRICH_API ?? 'http://localhost:8010',
      '/media': process.env.LBRICH_API ?? 'http://localhost:8010',
    },
  },
  resolve: {
    alias: { '@': path.resolve(import.meta.dirname, './src') },
  },
})
