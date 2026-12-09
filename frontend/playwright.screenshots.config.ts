import { defineConfig } from "@playwright/test";
import base from "./playwright.config";

// Same seeded backend and Vite server as the smoke test; only the files differ.
export default defineConfig({
  ...base,
  testDir: "./scripts",
  testMatch: "screenshots.ts",
});
