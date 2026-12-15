/**
 * Opt-in production browser acceptance against existing demonstration accounts.
 * Uses only normal login/navigation/playback, no content creation or deletion.
 * Never logs credentials or stores browser traces.
 */
import { chromium } from "@playwright/test";
import assert from "node:assert/strict";
import { homedir } from "node:os";
import { readFile, mkdir } from "node:fs/promises";
import { resolve } from "node:path";

const url = new URL(process.argv[2] || "");
if (url.protocol !== "https:" || url.pathname !== "/" || url.username || url.password || url.search || url.hash) {
  throw new Error("Provide the configured HTTPS origin");
}
const accounts = JSON.parse(await readFile(resolve(homedir(), ".config/focusflow/shared-demo-credentials.json"), "utf8"));
const out = resolve("../data/releases");
await mkdir(out, { recursive: true });
const browser = await chromium.launch({headless:true});
const courseName = "資料庫系統｜SQL JOIN 實作";
const lessonName = "LEFT JOIN｜保留左表的所有資料";

async function login(page, role) {
  await page.goto(url.origin+"/app/", {waitUntil:"networkidle"});
  if (role === "teacher") await page.getByRole("button",{name:"教師",exact:true}).click();
  await page.getByLabel("Email",{exact:true}).fill(accounts[role].email);
  await page.getByLabel("密碼",{exact:true}).fill(accounts[role].password);
  await page.getByRole("button",{name:"登入",exact:true}).click();
  await page.getByRole("heading",{name:"你好，"+accounts[role].name}).waitFor();
}

async function nav(page, name) {
  const menu = page.getByRole("button",{name:"選單",exact:true});
  if (await menu.isVisible()) await menu.click();
  await page.locator("nav").getByRole("button",{name,exact:true}).click();
}

async function courseTool(page, name) {
  await nav(page,"我的課程");
  await page.getByRole("button",{name:courseName}).click();
  await page.locator(".course-learning-tabs").getByRole("button",{name:new RegExp(name)}).click();
}

async function play(video) {
  await video.waitFor();
  await video.evaluate(async v=>{
    if (v.readyState===0) await new Promise((resolve,reject)=>{
      const timer=setTimeout(()=>reject(new Error("Media loading timeout")),15000);
      v.addEventListener("loadedmetadata",()=>{clearTimeout(timer);resolve();},{once:true});
      v.addEventListener("error",()=>{clearTimeout(timer);reject(new Error("Media error"));},{once:true});
    });
    const start=v.currentTime;
    await v.play();
    await new Promise((resolve,reject)=>{
      const timer=setTimeout(()=>{clearInterval(check);reject(new Error("Playback did not advance"));},10000);
      const check=setInterval(()=>{
        if (v.currentTime>start){clearTimeout(timer);clearInterval(check);resolve();}
      },50);
    });
    v.pause();
  });
}

async function checkViewport(page,width) {
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth)<=width,"Horizontal overflow");
}

async function checkPage(name, role, viewport, run) {
  const context=await browser.newContext({viewport});
  const page=await context.newPage();
  const errors=[];
  page.on("pageerror",e=>errors.push(e.message));
  try {
    await login(page,role);
    await run(page);
    await checkViewport(page,viewport.width);
    assert.deepEqual(errors,[],"Browser runtime errors");
    console.log("PASS",name);
  } finally {
    // A fresh browser context avoids persistent client credentials. Logout is best effort.
    try {
      const menu=page.getByRole("button",{name:"選單",exact:true});
      if (await menu.isVisible()) await menu.click({timeout:1000});
      const logout=page.getByRole("button",{name:"登出",exact:true});
      if (await logout.isVisible()) await logout.click({timeout:2000});
    } catch {}
    await context.close();
  }
}

try {
  await checkPage("HTTPS student course, video playback, existing citations, related shorts, desktop lab","student",{width:1440,height:1000},async page=>{
    await nav(page,"我的課程");
    await page.getByRole("button",{name:courseName}).click();
    await page.getByRole("button",{name:lessonName}).click();
    const video=page.locator("video").first();
    await play(video);
    const transcript=page.locator(".transcript button");
    await transcript.first().waitFor();
    const timestamps=await transcript.locator("strong").allTextContents();
    const target=timestamps.at(-1).trim().split(":").reduce((n,v)=>n*60+Number(v),0);
    assert.ok(Number.isFinite(target),"Transcript timestamp");
    await video.evaluate((v,t)=>{v.currentTime=t>1?0:Math.min(3,v.duration/2);},target);
    await transcript.last().click();
    await page.waitForFunction(t=>Math.abs(document.querySelector("video").currentTime-t)<0.8 && !document.querySelector("video").seeking,target,{timeout:15000});
    console.log("Transcript seek:",timestamps.at(-1));
    await page.getByRole("heading",{name:"這部影片，這樣學。"}).waitFor();
    const citation=page.locator(".chat-history .citation").first();
    await citation.waitFor({timeout:15000});
    await citation.click();
    await page.locator(".study-actions").first().waitFor();
    await page.screenshot({path:resolve(out,"production-student-desktop.png"),animations:"disabled"});
    await nav(page,"短影音牆");
    await play(page.locator("video").first());
    await courseTool(page,"AI 互動實驗室");
    const studio=page.locator(".sql-studio");
    await studio.getByRole("button",{name:"INNER JOIN",exact:true}).click();
    assert.doesNotMatch(await studio.locator(".sql-result").innerText(),/NULL/);
    await studio.getByRole("button",{name:"LEFT JOIN",exact:true}).click();
    assert.match(await studio.locator(".sql-result").innerText(),/NULL/);
    await page.screenshot({path:resolve(out,"production-lab-desktop.png"),animations:"disabled"});
  });
  await checkPage("HTTPS student mobile navigation, SQL board and responsive layout","student",{width:393,height:852},async page=>{
    await courseTool(page,"AI 互動教室");
    const result=page.locator('[aria-label="查詢結果"]');
    await page.getByRole("button",{name:"LEFT JOIN",exact:true}).click();
    assert.match(await result.innerText(),/NULL/);
    await checkViewport(page,393);
    await page.screenshot({path:resolve(out,"production-classroom-mobile.png"),animations:"disabled"});
    await courseTool(page,"AI 互動實驗室");
    await page.locator(".sql-experiments").getByRole("button",{name:/ON vs WHERE/}).click();
    await page.getByRole("button",{name:"條件放在 WHERE",exact:true}).click();
    assert.doesNotMatch(await page.locator(".sql-result").innerText(),/NULL/);
    await checkViewport(page,393);
  });
  await checkPage("HTTPS teacher login, course roster and existing short-video management","teacher",{width:1440,height:1000},async page=>{
    await nav(page,"課程管理");
    await page.getByRole("button",{name:courseName}).click();
    await page.getByRole("button",{name:"修課名單",exact:true}).click();
    await page.getByText(accounts.student.email,{exact:false}).waitFor();
    await page.getByRole("button",{name:"AI 短影音",exact:true}).click();
    await page.getByText("已發布",{exact:true}).first().waitFor();
    // Avoid screenshots of student identifiers or other teacher data.
  });
} finally {
  await browser.close();
}
