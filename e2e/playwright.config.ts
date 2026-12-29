import { defineConfig, devices } from "@playwright/test";

// One project per application. Each project talks only to its own origin; no test crosses applications.
const apps = [
  { name: "erp", port: 8101 },
  { name: "wms", port: 8102 },
  { name: "tms", port: 8103 },
  { name: "crm", port: 8104 },
  { name: "knowledge", port: 8105 },
  { name: "analytics", port: 8106 },
  { name: "edi", port: 8107 },
];

export default defineConfig({
  testDir: ".",
  timeout: 60_000,
  retries: 0,
  use: { headless: true, screenshot: "only-on-failure", trace: "retain-on-failure" },
  projects: apps.map((app) => ({
    name: app.name,
    testMatch: new RegExp(`${app.name}\.spec\.ts$`),
    use: { ...devices["Desktop Chrome"], baseURL: `http://localhost:${app.port}` },
  })),
});
