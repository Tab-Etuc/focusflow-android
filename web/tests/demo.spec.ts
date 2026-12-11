import { test, expect, type Page, type BrowserContext } from "@playwright/test";
import { mkdir } from "node:fs/promises";
import { join } from "node:path";

const output = process.env.FOCUSFLOW_DEMO_OUTPUT;
const password = process.env.FOCUSFLOW_UI_PASSWORD;
test.skip(
  !output || !password,
  "Run scripts.demo_video to capture the isolated live application",
);

async function navigate(page: Page, name: string) {
  await expect(page.getByRole("heading", { name: "你好，UI student" })).toBeVisible();
  const menu = page.getByRole("button", { name: "選單", exact: true });
  if (await menu.isVisible()) await menu.click();
  await expect(page.locator("nav").getByRole("button", { name, exact: true })).toBeVisible();
  await page.locator("nav").getByRole("button", { name, exact: true }).click({timeout: 10000});
}
async function lesson(page: Page) {
  await navigate(page, "我的課程");
  await page.getByRole("button", { name: /Synthetic SQL/ }).click();
  await page.getByRole("button", { name: /JOIN lesson/ }).click();
  await expect(
    page.getByRole("heading", { name: "JOIN lesson" }),
  ).toBeVisible();
}
async function record(
  context: BrowserContext,
  name: string,
  operation: (p: Page) => Promise<void>,
) {
  const page = await context.newPage();
  try {
    await page.goto("/app/");
    await operation(page);
    // Keep the verified outcome on screen and retain the preceding real interaction.
    await page.waitForTimeout(1500);
    await page.screenshot({
      path: join(output!, name + ".png"),
      animations: "disabled",
    });
    await page.waitForTimeout(2000);
  } finally {
    await page.close();
  }
  await page.video()!.saveAs(join(output!, name + ".webm"));
}

test("record actual FocusFlow mobile-width UI in Chromium", async ({
  browser,
  baseURL,
}) => {
  test.setTimeout(300000);
  await mkdir(output!, { recursive: true });
  const context = await browser.newContext({
    baseURL,
    viewport: { width: 414, height: 808 },
    recordVideo: { dir: output!, size: { width: 414, height: 808 } },
  });
  try {
    await record(context, "home", async (page) => {
      await page
        .getByLabel("Email", { exact: true })
        .fill("student@example.test");
      await page.getByLabel("密碼", { exact: true }).fill(password!);
      await page.getByRole("button", { name: "登入", exact: true }).click();
      await expect(
        page.getByRole("heading", { name: "你好，UI student" }),
      ).toBeVisible();
    });
    await record(context, "course", async (page) => {
      await expect(
        page.getByRole("heading", { name: "你好，UI student" }),
      ).toBeVisible();
      await lesson(page);
      const video = page.locator("video");
      await expect
        .poll(() => video.evaluate((v) => (v as HTMLVideoElement).readyState))
        .toBeGreaterThan(0);
      await video.evaluate((v) => (v as HTMLVideoElement).play());
      await expect
        .poll(() => video.evaluate((v) => (v as HTMLVideoElement).currentTime))
        .toBeGreaterThan(0);
    });
    await record(context, "qa", async (page) => {
      await lesson(page);
      await page
        .getByLabel("問題（最多 50 字）")
        .fill("LEFT JOIN 保留哪一張表？");
      await page.getByRole("button", { name: "提問", exact: true }).click();
      await expect(page.locator(".answer")).toContainText("左表", {
        timeout: 150000,
      });
      await expect(
        page.getByRole("button", { name: /JOIN lesson · 00:02/ }).first(),
      ).toBeVisible();
      await page.locator(".answer").first().scrollIntoViewIfNeeded();
    });
    await record(context, "quiz", async (page) => {
      await lesson(page);
      await page.getByRole("button", { name: "產生三題練習" }).click();
      await expect(page.getByRole("radio")).toHaveCount(12);
      for (let i = 0; i < 3; i++)
        await page
          .getByRole("radio")
          .nth(i * 4)
          .check();
      await page.getByRole("button", { name: "提交測驗" }).click();
      await expect(page.getByText("得分：3 / 3")).toBeVisible();
    });
    await record(context, "shorts", async (page) => {
      await navigate(page, "短影音牆");
      await expect(
        page.getByRole("heading", { name: "SQL｜LEFT JOIN" }),
      ).toBeVisible();
      const video = page.locator("video");
      await expect
        .poll(() => video.evaluate((v) => (v as HTMLVideoElement).readyState))
        .toBeGreaterThan(0);
      await video.evaluate((v) => (v as HTMLVideoElement).play());
      await expect
        .poll(() => video.evaluate((v) => (v as HTMLVideoElement).currentTime))
        .toBeGreaterThan(0);
    });
  } finally {
    await context.close();
  }
});
