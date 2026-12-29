import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Production traffic goes through nginx (see nginx.conf). For `npm run dev`, /api is
// proxied to a locally running portal backend; override with API_PROXY if needed.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": process.env.API_PROXY ?? "http://localhost:8000",
    },
  },
});
