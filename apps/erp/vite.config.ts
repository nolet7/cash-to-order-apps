import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// In production the ERP service serves this build and its API from one origin.
// `npm run dev` proxies API calls to a running ERP on the temporary host port.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  build: { outDir: "dist", emptyOutDir: true, sourcemap: false },
  server: {
    port: 5180,
    proxy: {
      "/v2": "http://localhost:18101",
      "/v1": "http://localhost:18101",
    },
  },
});
