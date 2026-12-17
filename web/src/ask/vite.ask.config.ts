import tailwindcss from '@tailwindcss/vite'
import { defineConfig } from 'vite'

// Side dev server for the ask demo harness only; its own dep cache so it never disturbs the main dev server.
export default defineConfig({ plugins: [tailwindcss()], cacheDir: 'node_modules/.vite-ask', server: { port: 5198, strictPort: true, hmr: false, watch: null } })
