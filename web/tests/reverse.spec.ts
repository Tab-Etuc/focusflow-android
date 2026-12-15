import { test, expect } from "@playwright/test";

const password = process.env.FOCUSFLOW_UI_PASSWORD;
test.skip(!password, "Use scripts.run_web_smoke reverse.spec.ts");

test("real AI student follows the teacher's explanation and generates feedback", async ({page}) => {
  test.setTimeout(240000);
  const errors: string[] = [];
  page.on("pageerror", e => errors.push(e.message));
  await page.addInitScript(() => {
    const play = HTMLMediaElement.prototype.play;
    HTMLMediaElement.prototype.play = async function() {
      await play.call(this);
      if (this instanceof HTMLAudioElement && this.src.startsWith("blob:")) {
        this.addEventListener("timeupdate", () => {
          if (this.currentTime > 0) document.documentElement.dataset.neuralAudioPlayed = "true";
        }, {once:true});
      }
    };
  });
  await page.goto("/app/");
  await page.getByLabel("Email", {exact:true}).fill("student@example.test");
  await page.getByLabel("密碼", {exact:true}).fill(password!);
  await page.getByRole("button", {name:"登入",exact:true}).click();
  await page.locator("nav").getByRole("button",{name:"我的課程",exact:true}).click();
  await page.getByRole("button",{name:/Synthetic SQL/}).click();
  await expect(page.locator("nav").getByRole("button",{name:/互動教室|互動實驗室|反轉教室/})).toHaveCount(0);
  const tabs = page.locator(".course-learning-tabs");
  await tabs.getByRole("button",{name:/AI 互動實驗室/}).click();
  await expect(page.locator(".sql-studio")).toBeVisible();
  await tabs.getByRole("button",{name:/AI 互動教室/}).click();
  await expect(page.getByRole("heading",{name:"AI 互動教室",exact:true})).toBeVisible();
  await page.getByRole("button",{name:"LEFT JOIN",exact:true}).click();
  await expect(page.locator('[aria-label="查詢結果"]')).toContainText("NULL");
  const teacherAudio = page.waitForResponse(r => r.url().endsWith("/classroom/speech") && r.request().postDataJSON().speaker==="teacher", {timeout:90000});
  const studentAudio = page.waitForResponse(r => r.url().endsWith("/classroom/speech") && r.request().postDataJSON().speaker==="student", {timeout:90000});
  await page.getByRole("button",{name:"語音講解",exact:true}).click();
  for (const response of await Promise.all([teacherAudio, studentAudio])) {
    expect(response.status(), "Classroom neural voice").toBe(200);
    expect((await response.body()).length).toBeGreaterThan(1000);
  }
  await tabs.getByRole("button",{name:/AI 反轉教室/}).click();
  await page.getByRole("button",{name:/JOIN lesson/}).click();
  await page.getByLabel("想教的觀念（選填）").fill("LEFT JOIN");
  const start = page.waitForResponse(r => r.url().endsWith("/reverse-classroom") && r.request().method()==="POST", {timeout:90000});
  const speech = page.waitForResponse(r => r.url().endsWith("/classroom/speech") && r.request().method()==="POST", {timeout:120000});
  await page.getByRole("button",{name:"開始教學"}).click();
  const created = await start;
  expect(created.status(), await created.text()).toBe(201);
  const first = await created.json();
  expect(first.grounded).toBe(true);
  await expect(page.locator(".reverse-message.current")).toContainText(first.question);
  const voice = await speech;
  expect(voice.status(), "Neural speech provider").toBe(200);
  expect(voice.headers()["content-type"]).toContain("audio/mpeg");
  const bytes = [...await voice.body()];
  expect(bytes.length).toBeGreaterThan(1000);
  const duration = await page.evaluate(async data => {
    const audio = new AudioContext();
    try { return (await audio.decodeAudioData(new Uint8Array(data).buffer)).duration; }
    finally { await audio.close(); }
  }, bytes);
  expect(duration).toBeGreaterThan(0.2);
  await page.evaluate(()=>delete document.documentElement.dataset.neuralAudioPlayed);
  await page.getByRole("button",{name:"播放問題",exact:false}).click();
  await expect.poll(()=>page.locator("html").getAttribute("data-neural-audio-played"),{timeout:10000}).toBe("true");
  await page.getByRole("button",{name:"語音開啟",exact:true}).click();
  const answer = page.getByLabel("輪到你講解了");
  await answer.fill("LEFT JOIN 只保留左右都有配對的資料列。");
  let turn = page.waitForResponse(r=>r.url().endsWith("/turn") && r.request().method()==="POST",{timeout:90000});
  await page.getByRole("button",{name:"回答學生"}).click();
  const followed = await turn;
  expect(followed.status(), await followed.text()).toBe(200);
  const next = await followed.json();
  expect(next.question).toBeTruthy();
  expect(next.question).not.toBe(first.question);
  expect(next.rounds[0].answer).toContain("只保留");
  await expect(page.locator(".reverse-message.current")).toContainText(next.question);
  await page.setViewportSize({width:390,height:844});
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await answer.fill("我修正：LEFT JOIN 保留左表所有資料，右表沒有配對的欄位填入 NULL。INNER JOIN 才只保留有配對的資料列。例如沒有選課的小安也要保留。");
  turn = page.waitForResponse(r=>r.url().endsWith("/turn") && r.request().method()==="POST",{timeout:90000});
  await page.getByRole("button",{name:"結束並評量"}).click();
  const finished = await turn;
  expect(finished.status(),await finished.text()).toBe(200);
  const result = await finished.json();
  expect(result.rounds).toHaveLength(2);
  expect(result.report).toBeTruthy();
  expect(Object.values(result.report.scores).every(v => typeof v==="number" && v>=0 && v<=100)).toBe(true);
  await expect(page.getByRole("heading",{name:"你的教學成果"})).toBeVisible();
  await expect(page.locator(".reverse-metrics progress")).toHaveCount(4);
  await expect(page.locator(".reverse-next")).toContainText(result.report.next_step);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await page.screenshot({path:"../data/releases/reverse-classroom-mobile.png",fullPage:true});
  console.log("Question:",first.question,"Follow-up:",next.question,"Scores:",result.report.scores,"MP3 seconds:",duration);
  expect(errors).toEqual([]);
});
