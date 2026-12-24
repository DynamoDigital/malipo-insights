import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// base './' so the built bundle works regardless of the path nginx serves it from.
export default defineConfig({
  plugins: [react()],
  base: './',
  server: { port: 5173, host: true },
})
