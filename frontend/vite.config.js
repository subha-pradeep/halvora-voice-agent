import { fileURLToPath } from "node:url"
import tailwindcss from "@tailwindcss/vite"
import react from "@vitejs/plugin-react"
import { defineConfig } from "vite"

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      // Lets us write "@/lib/utils" instead of "../../lib/utils"
      "@": fileURLToPath(new URL("./src", import.meta.url)),
    },
  },
  server: {
    // In development, pass API and live audio traffic on to FastAPI
    proxy: {
      "/api": "http://127.0.0.1:8000",
      "/ws": { target: "ws://127.0.0.1:8000", ws: true },
    },
  },
})
