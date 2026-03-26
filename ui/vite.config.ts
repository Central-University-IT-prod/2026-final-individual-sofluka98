import { defineConfig } from "vite"
import react from "@vitejs/plugin-react"

export default defineConfig({
  plugins: [react()],
  base: "/insights/",
  server: {
    proxy: {
      "/auth": "http://localhost:8000",
      "/experiments": "http://localhost:8000",
      "/experiment": "http://localhost:8000",
      "/report": "http://localhost:8000",
    },
  },
})
