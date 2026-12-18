import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  build: {
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (id.includes('/design/overlays/')) return 'overlays'
          if (id.includes('/design/screens/')) return 'screens'
        },
      },
    },
  },
})
