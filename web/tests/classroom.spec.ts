import { test, expect, type Page } from "@playwright/test";
import { randomUUID } from "node:crypto";

test.skip(
  !process.env.FOCUSFLOW_CLASSROOM_LIVE,
  "Use scripts.run_classroom_smoke against an isolated database",
);

async function enter(page: Page) {
  const email = randomUUID() + "@example.test";
  const password = randomUUID();
  const created = await page.request.post("/auth/register", {
    data: { name: "Classroom smoke", email, password },
  });
  expect(created.status()).toBe(201);
  await page.goto("/app/");
  await page.getByLabel("Email", { exact: true }).fill(email);
  await page.getByLabel("密碼", { exact: true }).fill(password);
  await page.getByRole("button", { name: "登入", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "你好，Classroom smoke" }),
  ).toBeVisible();
  const menu = page.getByRole("button", { name: "選單", exact: true });
  if (await menu.isVisible()) await menu.click();
  await page
    .locator("nav")
    .getByRole("button", { name: "AI 互動教室", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "AI 互動教室", exact: true }),
  ).toBeVisible();
}

test("desktop: live SQL board, adaptive explanation and actual generated course", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await enter(page);
  const result = page.locator('[aria-label="查詢結果"]');
  await expect(result).not.toContainText("小安");
  await page.getByRole("button", { name: "LEFT JOIN", exact: true }).click();
  await expect(result).toContainText("小安");
  await expect(result).toContainText("NULL");
  await page.getByRole("button", { name: "INNER JOIN", exact: true }).click();
  await expect(result).not.toContainText("小安");
  await page.getByRole("button", { name: /把該學生移除/ }).click();
  await expect(page.getByText("AI 補救教學 · 已切換到對應白板")).toBeVisible();
  await expect(result).toContainText("NULL");
  await expect(
    page.locator(".class-progress button[aria-current=step]"),
  ).toContainText("動手切換 JOIN");
  await page.getByRole("button", { name: /保留學生，課程顯示 NULL/ }).click();
  await expect(page.getByText("觀念掌握！")).toBeVisible();
  await page.screenshot({
    path: "../data/releases/classroom-desktop.png",
    fullPage: true,
    animations: "disabled",
  });
  await page.getByLabel("想學什麼？").fill("二分搜尋");
  const response = page.waitForResponse((r) =>
    r.url().endsWith("/classroom/generate"),
  );
  await page.getByRole("button", { name: "生成課堂" }).click();
  const generated = await response;
  expect(generated.status(), await generated.text()).toBe(200);
  const data = await generated.json();
  expect(data.scenes).toHaveLength(3);
  await expect(page.getByText("AI 生成 · 互動課程")).toBeVisible({
    timeout: 15000,
  });
  await expect(page.locator(".class-node")).toHaveCount(
    data.scenes[0].nodes.length,
  );
  await page.getByRole("button", { name: "下一步" }).click();
  await expect(
    page.locator(".class-progress button[aria-current=step]"),
  ).toContainText(data.scenes[1].title);
  await page.screenshot({
    path: "../data/releases/classroom-generated.png",
    fullPage: true,
    animations: "disabled",
  });
  console.log("Generated lesson:", JSON.stringify(data));
  expect(errors).toEqual([]);
});


test("30-second guided demo runs through simulated remediation and can be interrupted", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 720 });
  await enter(page);
  const result = page.locator('[aria-label="查詢結果"]');
  const start = page.getByRole("button", { name: "30 秒展示", exact: true });
  await start.click();
  await expect(page.getByText("30 秒自動展示 · AI 老師講解")).toBeVisible();
  await expect(result).not.toContainText("NULL");
  await expect(page.getByText("30 秒自動展示 · AI 同學提問")).toBeVisible({ timeout: 8000 });
  await expect(page.locator(".class-role.student.speaking")).toBeVisible();
  await expect(page.getByText("30 秒自動展示 · 即時白板實驗")).toBeVisible({ timeout: 8000 });
  await expect(result).toContainText("NULL");
  await expect(page.getByText("AI 補救教學 · 已切換到對應白板")).toBeVisible({ timeout: 10000 });
  await expect(result.locator(".spotlight")).toContainText("小安");
  const feedback = await page.locator(".class-feedback").boundingBox();
  expect(feedback!.y + feedback!.height).toBeLessThanOrEqual(720);
  await page.screenshot({
    path: "../data/releases/classroom-demo-remediation.png",
    fullPage: true,
    animations: "disabled",
  });
  await expect(page.getByText("觀念掌握！")).toBeVisible({ timeout: 10000 });
  await expect(page.getByText("30 秒自動展示 · 展示完成")).toBeVisible({ timeout: 10000 });
  await expect(page.locator(".class-demo-track .done")).toHaveCount(5);
  await page.getByRole("button", { name: "離開展示" }).click();
  await start.click();
  await page.getByRole("button", { name: "LEFT JOIN", exact: true }).click();
  await expect(start).toBeVisible();
  await expect(page.getByText("30 秒自動展示 · AI 老師講解")).toHaveCount(0);
  await expect(result).toContainText("NULL");
  await page.waitForTimeout(5500);
  await expect(result).toContainText("NULL");
  await expect(page.locator(".class-demo-status")).toHaveCount(0);
});

test("mobile: actual navigation and interactive board", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await enter(page);
  await page.getByRole("button", { name: "LEFT JOIN", exact: true }).click();
  await expect(page.locator('[aria-label="查詢結果"]')).toContainText("NULL");
  await page.getByRole("button", { name: /把該學生移除/ }).click();
  await expect(page.getByText("AI 補救教學 · 已切換到對應白板")).toBeVisible();
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  await page.screenshot({
    path: "../data/releases/classroom-mobile.png",
    fullPage: true,
    animations: "disabled",
  });
});
