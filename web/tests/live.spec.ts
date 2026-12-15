import { test, expect, type Page } from "@playwright/test";
const password = process.env.FOCUSFLOW_UI_PASSWORD;
test.skip(!password, "Use scripts.run_web_smoke for isolated live backend");

async function login(page: Page, role: "student" | "teacher" | "admin") {
  await page.goto("/app/");
  if (role !== "student")
    await page
      .getByRole("button", {
        name: role === "teacher" ? "教師" : "管理員",
        exact: true,
      })
      .click();
  await page.getByLabel("Email", { exact: true }).fill(role + "@example.test");
  await page.getByLabel("密碼", { exact: true }).fill(password!);
  await page.getByRole("button", { name: "登入", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "你好，UI " + role }),
  ).toBeVisible();
}
test("desktop student: actual media, transcript, model answer, citation, grading and shorts", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (err) => errors.push(err.message));
  await login(page, "student");
  await page
    .getByRole("button", { name: "我的課程", exact: true })
    .first()
    .click();
  await page.getByRole("button", { name: /Synthetic SQL/ }).click();
  await page.getByRole("button", { name: /JOIN lesson/ }).click();
  const video = page.locator("video");
  await expect
    .poll(() => video.evaluate((v) => (v as HTMLVideoElement).readyState), {
      timeout: 30000,
    })
    .toBeGreaterThan(0);
  await video.evaluate((v) => (v as HTMLVideoElement).play());
  await expect
    .poll(() => video.evaluate((v) => (v as HTMLVideoElement).currentTime))
    .toBeGreaterThan(0);
  await video.evaluate((v) => (v as HTMLVideoElement).pause());
  await page.locator(".transcript").getByRole("button", { name: /00:02.*LEFT JOIN/ }).click();
  await expect
    .poll(() => video.evaluate((v) => (v as HTMLVideoElement).currentTime))
    .toBeGreaterThanOrEqual(2);
  await page
    .getByLabel("問題（最多 50 字）")
    .fill("LEFT JOIN keeps which table?");
  await page.getByRole("button", { name: "提問", exact: true }).click();
  const citation = page
    .locator(".citation").filter({ hasText: "JOIN lesson" }).filter({ hasText: "00:02" })
    .first();
  await expect(citation).toBeVisible({ timeout: 150000 });
  await citation.click();
  await expect(page.locator(".answer")).toContainText("左表");
  await page.getByRole("button", { name: "產生三題練習" }).click();
  await expect(page.getByRole("radio")).toHaveCount(12);
  for (let i = 0; i < 3; i++)
    await page
      .getByRole("radio")
      .nth(i * 4)
      .check();
  await page.getByRole("button", { name: "提交測驗" }).click();
  await expect(page.getByText("得分：3 / 3")).toBeVisible();
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({
    path: "../data/releases/web-demo-lesson.png",
    animations: "disabled",
  });
  await page.getByRole("button", { name: "短影音牆", exact: true }).click();
  await page.getByRole("button", { name: /SQL｜LEFT JOIN/ }).click();
  await expect(page.getByRole("heading", { name: "SQL｜LEFT JOIN" })).toBeVisible();
  const short = page.locator("video");
  await expect
    .poll(() => short.evaluate((v) => (v as HTMLVideoElement).readyState), {
      timeout: 30000,
    })
    .toBeGreaterThan(0);
  await short.evaluate((v) => (v as HTMLVideoElement).play());
  await expect
    .poll(() => short.evaluate((v) => (v as HTMLVideoElement).currentTime))
    .toBeGreaterThan(0);
  expect(errors).toEqual([]);
});
test("teacher: approved script to real rendered video and publication", async ({
  page,
}) => {
  await login(page, "teacher");
  await page
    .getByRole("button", { name: "課程管理", exact: true })
    .first()
    .click();
  await page.getByRole("button", { name: /Synthetic SQL/ }).click();
  await page.getByRole("button", { name: "AI 短影音", exact: true }).click();
  await page.getByRole("button", { name: /第二支 SQL 教學/ }).click();
  await page.getByLabel("已揭露 AI 輔助製作", { exact: true }).check();
  await page.getByLabel("同意將核准的腳本旁白送至語音服務").check();
  await page.getByRole("button", { name: "AI 自動生成影片" }).click();
  await expect(page.getByText("已加入影片生成佇列")).toBeVisible();
  const asset = page
    .getByTestId(/^asset-/)
    .filter({ has: page.getByText("第二支 SQL 教學", { exact: true }) });
  await expect(asset).toBeVisible({ timeout: 120000 });
  await asset.getByRole("button", { name: "預覽影片" }).click();
  await expect
    .poll(
      () =>
        asset
          .locator("video")
          .evaluate((v) => (v as HTMLVideoElement).readyState),
      { timeout: 30000 },
    )
    .toBeGreaterThan(0);
  await asset.getByRole("button", { name: "核准發布" }).click();
  await expect(asset).toContainText("已發布");
});
test("mobile responsive view and admin access use the same application", async ({
  page,
}) => {
  await page.setViewportSize({ width: 393, height: 852 });
  await login(page, "admin");
  await page.getByRole("button", { name: "選單", exact: true }).click();
  await page.getByRole("button", { name: "帳號管理", exact: true }).click();
  await expect(page.getByRole("heading", { name: "帳號管理" })).toBeVisible();
  await expect(page.getByText("student@example.test")).toBeVisible();
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(393);
  await expect
    .poll(() =>
      page
        .locator(".sidebar")
        .evaluate((el) => el.getBoundingClientRect().right),
    )
    .toBeLessThanOrEqual(0);
  await page.screenshot({
    path: "../data/releases/web-demo-mobile.png",
    animations: "disabled",
    fullPage: true,
  });
});

test("student encrypted offline media, notes, restored session, LINE and reports", async ({
  page,
  context,
}) => {
  await login(page, "student");
  await page.getByRole("button", { name: "離線筆記", exact: true }).click();
  await page.getByLabel("筆記內容").fill("LEFT JOIN：左表保留。");
  await page.getByRole("button", { name: "儲存筆記" }).click();
  await expect(page.getByText("筆記已儲存")).toBeVisible();
  await page.getByRole("button", { name: "我的課程", exact: true }).click();
  await page.getByRole("button", { name: /Synthetic SQL/ }).click();
  await page.getByRole("button", { name: /JOIN lesson/ }).click();
  await page.getByRole("button", { name: "下載離線教材" }).click();
  await expect(page.getByText("已加密下載至離線教材")).toBeVisible({
    timeout: 30000,
  });
  await page.getByRole("button", { name: "LINE 助教", exact: true }).click();
  const binding = page.getByRole("button", { name: "產生一次性綁定碼" });
  await expect(page.getByText("尚未綁定", {exact:true})).toBeVisible();
  if (await binding.isEnabled()) {
    await binding.click();
    await expect(page.getByText(/^綁定 [A-Za-z0-9_-]+$/)).toBeVisible();
  } else {
    await expect(page.getByText("LINE 助教已內建，服務憑證尚未設定。網頁課程問答仍可使用。")).toBeVisible();
  }
  await page.getByRole("button", { name: "問題回報", exact: true }).click();
  await page.getByLabel("類別", { exact: true }).fill("跨平台驗收");
  await page.getByLabel("問題描述").fill("合成測試回報");
  await page.getByRole("button", { name: "送出回報" }).click();
  await expect(page.getByText("回報已送出")).toBeVisible();
  await expect
    .poll(() => page.evaluate(() => !!navigator.serviceWorker.controller))
    .toBe(true);
  await context.setOffline(true);
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "你好，UI student" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "離線筆記", exact: true }).click();
  await expect(page.getByLabel("筆記內容")).toHaveValue(
    "LEFT JOIN：左表保留。",
  );
  await page.getByRole("button", { name: "離線教材", exact: true }).click();
  await page.getByRole("button", { name: "離線播放" }).click();
  const video = page.locator("video");
  await expect
    .poll(() => video.evaluate((v) => (v as HTMLVideoElement).readyState))
    .toBeGreaterThan(0);
  await video.evaluate((v) => (v as HTMLVideoElement).play());
  await expect
    .poll(() => video.evaluate((v) => (v as HTMLVideoElement).currentTime))
    .toBeGreaterThan(0);
  await context.setOffline(false);
  await page.getByRole("button", { name: "返回", exact: true }).click();
  await page.getByRole("button", { name: "刪除下載" }).click();
  await expect(page.getByText("目前沒有有效的離線教材")).toBeVisible();
  await page.getByRole("button", { name: "登出", exact: true }).click();
  await expect(page.getByRole("heading", { name: "歡迎回來" })).toBeVisible();
});

test("teacher roster import, invitation and persistent batch history", async ({
  page,
}) => {
  await login(page, "teacher");
  await page
    .getByRole("button", { name: "課程管理", exact: true })
    .first()
    .click();
  await page.getByRole("button", { name: /Synthetic SQL/ }).click();
  await page.getByRole("button", { name: "修課名單", exact: true }).click();
  await page
    .getByLabel("CSV 名單")
    .setInputFiles({
      name: "roster.csv",
      mimeType: "text/csv",
      buffer: Buffer.from(
        "name,email,student_id\n測試學生,shared-test@example.test,S001\n",
      ),
    });
  await page.getByRole("button", { name: "匯入名單" }).click();
  await expect(page.getByText("名單匯入完成")).toBeVisible();
  await expect(page.getByText("shared-test@example.test")).toBeVisible();
  await expect(page.getByText(/邀請碼：/)).toBeVisible();
  await page.getByRole("button", { name: "影片管理", exact: true }).click();
  await page
    .getByRole("button", { name: /批次 #/ })
    .first()
    .click();
  await expect(
    page.getByText("JOIN lesson", { exact: true }).first(),
  ).toBeVisible();
});

test("admin review actual report and publish announcement", async ({
  page,
}) => {
  await login(page, "admin");
  await page.getByRole("button", { name: "問題回報管理", exact: true }).click();
  const report = page
    .locator(".card")
    .filter({ has: page.getByRole("heading", { name: "跨平台驗收" }) });
  await expect(report).toBeVisible();
  await report.getByLabel("處理狀態").selectOption("resolved");
  await report.getByLabel("處理備註").fill("已確認");
  await report.getByRole("button", { name: "更新回報" }).click();
  await expect(
    report.getByText("medium · resolved", { exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "通知中心", exact: true }).click();
  await page.getByLabel("公告標題").fill("驗收公告");
  await page.getByLabel("公告內容").fill("跨平台功能測試完成");
  await page.getByRole("button", { name: "發布公告" }).click();
  await expect(page.getByText("公告已發布")).toBeVisible();
});
