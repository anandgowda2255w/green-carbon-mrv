import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "./e2e",
  workers: 1,
  timeout: 60000,
  use: {
    baseURL: "http://127.0.0.1:5168",
    channel: process.env.CHROME_PATH ? undefined : process.env.CHROME_CHANNEL || "chrome",
    launchOptions: { executablePath: process.env.CHROME_PATH },
  },
  webServer: [
    {
      command:
        '"' + (process.env.PYTHON || "python") + '" -m tests.browser_backend',
      cwd: "..",
      url: "http://127.0.0.1:8068/openapi.json",
      timeout: 120000,
    },
    {
      command: "npm run dev -- --host 127.0.0.1 --port 5168 --strictPort",
      url: "http://127.0.0.1:5168",
      env: { API_URL: "http://127.0.0.1:8068" },
      timeout: 120000,
    },
  ],
});
