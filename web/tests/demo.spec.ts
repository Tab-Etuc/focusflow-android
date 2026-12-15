import { test, expect, type Page, type BrowserContext } from "@playwright/test";
import { mkdir } from "node:fs/promises";
import { join } from "node:path";

const output = process.env.FOCUSFLOW_DEMO_OUTPUT;
const password = process.env.FOCUSFLOW_UI_PASSWORD;
test.skip(!output || !password, "Run scripts.demo_video against the isolated live application");

async function navigate(page: Page, name: string) {
  await expect(page.getByRole("heading", { name: "你好，UI student" })).toBeVisible();
  await page.locator("nav").getByRole("button", { name, exact: true }).click();
}
async function lesson(page: Page) {
  await navigate(page, "我的課程");
  await page.getByRole("button", { name: /Synthetic SQL/ }).click();
  await page.getByRole("button", { name: /JOIN lesson/ }).click();
  await expect(page.getByRole("heading", { name: "JOIN lesson" })).toBeVisible();
}
async function classroom(page: Page) {
  await navigate(page, "我的課程");
  await page.getByRole("button", { name: /Synthetic SQL/ }).click();
  await page.locator(".course-learning-tabs").getByRole("button", { name: /AI 互動教室/ }).click();
  await expect(page.getByRole("heading", { name: "AI 互動教室", exact: true })).toBeVisible();
  await focusClassroom(page);
}
async function focusClassroom(page: Page) {
  await page.locator(".class-stage").evaluate(stage => {
    window.scrollBy(0, stage.getBoundingClientRect().top - 80);
  });
}
async function record(
  context: BrowserContext, name: string, operation: (p: Page) => Promise<void>,
) {
  const page = await context.newPage();
  const errors: string[] = [];
  page.on("pageerror", error => errors.push(error.message));
  try {
    await page.goto("/app/");
    await operation(page);
    await page.waitForTimeout(1800);
    await page.screenshot({ path: join(output!, name + ".png"), animations: "disabled" });
    await page.waitForTimeout(1800);
    expect(errors).toEqual([]);
  } finally {
    await page.close();
  }
  await page.video()!.saveAs(join(output!, name + ".webm"));
}

test("record authentic desktop learning workflow", async ({ browser, baseURL }) => {
  test.setTimeout(300000);
  await mkdir(output!, { recursive: true });
  const context = await browser.newContext({
    baseURL,
    viewport: { width: 1280, height: 800 },
    recordVideo: { dir: output!, size: { width: 1280, height: 800 } },
  });
  try {
    const login = await context.newPage();
    await login.goto("/app/");
    await login.getByLabel("Email", { exact: true }).fill("student@example.test");
    await login.getByLabel("密碼", { exact: true }).fill(password!);
    await login.getByRole("button", { name: "登入", exact: true }).click();
    await expect(login.getByRole("heading", { name: "你好，UI student" })).toBeVisible();
    await login.close();

    await record(context, "course", async page => {
      await lesson(page);
      const video = page.locator("video");
      await expect.poll(() => video.evaluate(v => (v as HTMLVideoElement).readyState)).toBeGreaterThan(0);
      const line = page.getByRole("button", { name: /00:02.*LEFT JOIN/ }).first();
      await line.click();
      await expect.poll(() => video.evaluate(v => (v as HTMLVideoElement).currentTime)).toBeGreaterThanOrEqual(2);
      await video.evaluate(v => (v as HTMLVideoElement).play());
      await expect.poll(() => video.evaluate(v => (v as HTMLVideoElement).currentTime)).toBeGreaterThan(2);
      await expect(line).toHaveClass(/active/);
      await page.waitForTimeout(1000);
    });
    await record(context, "qa", async page => {
      await lesson(page);
      await page.getByLabel("問題（最多 50 字）").fill("LEFT JOIN 保留哪一張表？");
      await page.getByRole("button", { name: "提問", exact: true }).click();
      const answer = page.locator(".answer").filter({ has: page.locator(".citations") }).first();
      await expect(answer).toContainText("左表", { timeout: 150000 });
      const citation = answer.locator(".citation").filter({hasText:"JOIN lesson"}).filter({hasText:"00:02"}).first();
      await expect(citation).toBeVisible();
      await citation.click();
      await expect.poll(() => page.locator("video").evaluate(v => (v as HTMLVideoElement).currentTime)).toBeGreaterThanOrEqual(2);
      await page.locator(".answer").first().scrollIntoViewIfNeeded();
      await page.waitForTimeout(800);
    });
    await record(context, "quiz", async page => {
      await lesson(page);
      await page.getByRole("button", { name: "產生三題練習" }).click();
      await expect(page.getByRole("radio")).toHaveCount(12);
      for (let i = 0; i < 3; i++) await page.getByRole("radio").nth(i * 4).check();
      await page.getByRole("button", { name: "提交測驗" }).click();
      const grade = page.getByText("得分：3 / 3");
      await expect(grade).toBeVisible();
      await grade.scrollIntoViewIfNeeded();
    });
    await record(context, "shorts", async page => {
      await navigate(page, "短影音牆");
      await expect(page.getByRole("heading", { name: "SQL｜LEFT JOIN" })).toBeVisible();
      const video = page.locator("video");
      await expect.poll(() => video.evaluate(v => (v as HTMLVideoElement).readyState)).toBeGreaterThan(0);
      await video.evaluate(v => (v as HTMLVideoElement).play());
      await expect.poll(() => video.evaluate(v => (v as HTMLVideoElement).currentTime)).toBeGreaterThan(0);
      await page.waitForTimeout(800);
    });
    await record(context, "classroom", async page => {
      await classroom(page);
      const result = page.locator('[aria-label="查詢結果"]');
      await expect(result).not.toContainText("小安");
      await expect(page.locator(".class-role.student")).toContainText("沒選課");
      await page.waitForTimeout(2500);
      await page.getByRole("button", { name: "下一步", exact: true }).click();
      await expect(result).toContainText("NULL");
      await page.waitForTimeout(1500);
    });
    await record(context, "remediation", async page => {
      await classroom(page);
      const result = page.locator('[aria-label="查詢結果"]');
      await page.getByRole("button", { name: /把該學生移除/ }).click();
      await expect(page.getByText("AI 補救教學 · 已切換到對應白板")).toBeVisible();
      await expect(result.locator(".spotlight")).toContainText("小安");
      await focusClassroom(page);
      const feedback = page.locator(".class-feedback");
      await expect(feedback).toBeInViewport({ ratio: 1 });
      await page.waitForTimeout(3900);
      await page.getByRole("button", { name: /保留學生，課程顯示 NULL/ }).click();
      await expect(page.getByText("觀念掌握！")).toBeVisible();
      await focusClassroom(page);
      await expect(feedback).toBeInViewport({ ratio: 1 });
    });
  } finally {
    await context.close();
  }
});
