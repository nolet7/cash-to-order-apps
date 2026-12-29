import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// In production the CRM service serves this build and its API from one origin.
// `npm run dev` proxies API calls to a running analytics service on port 18106.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  build: { outDir: "dist", emptyOutDir: true, sourcemap: false },
  server: {
    port: 5186,
    proxy: {
      "/v2": "http://localhost:18106",
      "/v1": "http://localhost:18106",
    },
  },
});
