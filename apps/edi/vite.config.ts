import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// In production the CRM service serves this build and its API from one origin.
// `npm run dev` proxies API calls to a running EDI service on port 18107.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  build: { outDir: "dist", emptyOutDir: true, sourcemap: false },
  server: {
    port: 5185,
    proxy: {
      "/v2": "http://localhost:18107",
      "/v1": "http://localhost:18107",
    },
  },
});
