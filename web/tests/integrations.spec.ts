import { test, expect } from "@playwright/test";

const password = process.env.FOCUSFLOW_UI_PASSWORD;
test.skip(!password, "Use scripts.run_web_smoke for isolated live backend");

test("LINE entry, course binding, source deep link and optional service degradation", async ({ page }) => {
  const pageErrors: string[] = [];
  page.on("pageerror", (error) => pageErrors.push(error.message));
  await page.goto("/app/?course=1&video=1&t=2");
  await page.getByLabel("Email", { exact: true }).fill("student@example.test");
  await page.getByLabel("密碼", { exact: true }).fill(password!);
  await page.getByRole("button", { name: "登入", exact: true }).click();
  await expect(page.getByRole("heading", { name: "JOIN lesson" })).toBeVisible();
  const video = page.locator("video");
  await expect.poll(() => video.evaluate((element) => (element as HTMLVideoElement).currentTime)).toBeGreaterThanOrEqual(2);
  await page.getByRole("button", { name: "LINE 助教", exact: true }).first().click();
  await expect(page.getByRole("heading", { name: "LINE 助教", exact: true })).toBeVisible();
  await expect(page.getByText("尚未綁定", { exact: true })).toBeVisible();
  const unconfigured = page.getByText("LINE 助教已內建，服務憑證尚未設定。網頁課程問答仍可使用。");
  await expect(unconfigured).toBeVisible();
  await expect(page.getByRole("button", { name: "產生一次性綁定碼" })).toBeDisabled();

  await page.getByRole("button", { name: "我的課程", exact: true }).first().click();
  await page.getByRole("button", { name: /Synthetic SQL/ }).click();
  await page.getByText("在 LINE 繼續學習", { exact: true }).click();
  await expect(page.getByRole("button", { name: "產生一次性綁定碼" })).toBeDisabled();
  expect(pageErrors).toEqual([]);
});
