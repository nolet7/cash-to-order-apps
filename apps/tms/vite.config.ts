import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// In production the TMS service serves this build and its API from one origin.
// `npm run dev` proxies API calls to a running TMS on port 18103.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  build: { outDir: "dist", emptyOutDir: true, sourcemap: false },
  server: {
    port: 5182,
    proxy: {
      "/v2": "http://localhost:18103",
      "/v1": "http://localhost:18103",
    },
  },
});
