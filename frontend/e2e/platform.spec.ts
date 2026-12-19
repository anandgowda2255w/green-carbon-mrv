import { test, expect } from "@playwright/test";
test("seeded overview, field evidence, role switch and grounded chat", async ({
  page,
}) => {
  await page.route(/^https?:\/\/(?!127\.0\.0\.1:)/, (route) => route.abort());
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "概要", exact: true }),
  ).toBeVisible();
  await expect(page.getByText("登録圃場", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "圃場詳細", exact: true }).click();
  await expect(page.getByRole("heading", { name: "証拠一覧" })).toBeVisible();
  await page
    .getByRole("button", { name: "AIアシスタント", exact: true })
    .click();
  await page.getByRole("textbox").fill("2026年の削減量は？");
  await page.getByRole("button", { name: "送信" }).click();
  await expect(page.locator(".answer")).toContainText("t CO2e");
  await expect(
    page.getByText("get_total_reduction", { exact: true }),
  ).toBeVisible();
  await page.getByLabel("デモ用ロール").selectOption("farmer-1");
  await expect(
    page.getByRole("button", { name: "中干し開始", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "審査ボード", exact: true }),
  ).toHaveCount(0);
});

test("review a cited draft and inspect the regional benchmark", async ({page})=>{
 await page.route(/^https?:\/\/(?!127\.0\.0\.1:)/,route=>route.abort());
 await page.setViewportSize({width:1440,height:980});
 await page.goto("/");
 await page.getByRole("button",{name:"レポート",exact:true}).click();
 const radar=page.locator(".radar");
 await expect(radar).toContainText("LightGBM");
 if(process.env.CAPTURE)await radar.screenshot({path:"../docs/screenshots/radar.png"});
 await radar.locator("select").selectOption("Sri-Lanka");
 await page.getByRole("button",{name:"根拠付き草案を作成"}).click();
 await page.getByRole("button",{name:"草案を承認"}).click();
 await expect(page.getByText("確認済み草案を保存")).toBeVisible();
 if(process.env.CAPTURE)await page.screenshot({path:"../docs/screenshots/review.png"});
});
