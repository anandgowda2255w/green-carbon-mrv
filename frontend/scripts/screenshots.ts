/**
 * Saves README screenshots to docs/screenshots/.
 * Run: npm run screenshots  (uses playwright.screenshots.config.ts)
 * The config starts the seeded offline demo backend (tests/browser_backend.py) and Vite,
 * exactly like the smoke test. Light mode, Japanese (the demo default).
 */
import { test, expect, type Page } from "@playwright/test";

const out = (name: string) => `../docs/screenshots/${name}.png`;

const pages: [string, string, string][] = [
  // [file name, path, text that shows the page has loaded]
  ["overview", "/", "登録圃場"],
  ["map", "/map", "地理院タイル"],
  ["field-detail", "/detail", "証拠一覧"],
  ["advisor", "/advisor", "排水管理の通知"],
  ["board", "/board", "変更履歴"],
  ["reports", "/reports", "モニタリング報告書（草案）"],
  ["assistant", "/assistant", "圃場データと資料への質問"],
  ["farmer", "/farmer", "中干し開始"],
];

async function open(page: Page, path: string, ready: string) {
  await page.addInitScript(() => localStorage.setItem("theme", "light"));
  await page.route(/^https?:\/\/(?!127\.0\.0\.1:)/, (route) => route.abort());
  await page.goto(path);
  await expect(page.getByText(ready).first()).toBeVisible();
  await page.waitForTimeout(800); // let charts and the map finish drawing
}

test.describe.configure({ mode: "serial" });

for (const [name, path, ready] of pages) {
  test(name, async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 1000 });
    await open(page, path, ready);
    if (name === "assistant") {
      await page.getByRole("textbox").fill("2026年の削減量は？");
      await page.getByRole("button", { name: "送信" }).click();
      await expect(page.locator(".answer")).toContainText("t CO2e");
    }
    await page.screenshot({ path: out(name), fullPage: true });
  });
}

test("farmer-mobile", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await open(page, "/farmer", "中干し開始");
  await page.screenshot({ path: out("farmer-mobile"), fullPage: true });
});
