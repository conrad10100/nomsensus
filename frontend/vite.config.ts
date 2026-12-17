import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    // In dev, forward API calls and WebSockets to FastAPI.
    proxy: { "/api": { target: "http://localhost:8000", ws: true } },
  },
});
