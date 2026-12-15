import { test, expect } from "@playwright/test";
const password = process.env.FOCUSFLOW_UI_PASSWORD;
test.skip(!password, "Use scripts.run_web_smoke for isolated live backend");

test("YouTube player failure preserves position and resumes first-party media", async ({page}) => {
  await page.addInitScript(() => {
    const browser = window as unknown as Record<string, any>;
    browser.YT = { Player: class {
      position = 0;
      constructor(_element: HTMLElement, private options: any) {
        browser.__focusflowYT = this;
        window.setTimeout(() => options.events.onReady({target:this}), 0);
      }
      getCurrentTime(){return this.position}
      getPlaybackRate(){return 1}
      getPlayerState(){return 2}
      seekTo(seconds: number){this.position=seconds}
      destroy(){}
      fail(){this.options.events.onError({target:this,data:100})}
    }};
  });
  // Only inject an optional YouTube playback ID into the real course metadata.
  // The fallback uses the live application's actual authenticated media grant.
  await page.route(/\/courses\/1\/videos(?:\/1)?(?:\?.*)?$/,async route=>{
    if(route.request().method()!=="GET")return route.continue();
    const response=await route.fetch();
    if(!response.ok())return route.fulfill({response});
    const body=await response.json();
    const add=(video:any)=>({...video,playback_youtube_id:"abcdefghijk"});
    await route.fulfill({response,json:body.items?{...body,items:body.items.map(add)}:add(body)});
  });
  await page.goto("/app/");
  await page.getByLabel("Email",{exact:true}).fill("student@example.test");
  await page.getByLabel("密碼",{exact:true}).fill(password!);
  await page.getByRole("button",{name:"登入",exact:true}).click();
  await page.getByRole("button",{name:"我的課程",exact:true}).first().click();
  await page.getByRole("button",{name:/Synthetic SQL/}).click();
  await page.getByRole("button",{name:/JOIN lesson/}).click();
  await expect(page.locator(".youtube-player")).toBeVisible();
  await expect.poll(()=>page.evaluate(()=>!!(window as any).__focusflowYT)).toBe(true);
  await page.evaluate(()=>{(window as any).__focusflowYT.position=2.5});
  await expect.poll(()=>page.locator(".transcript .active").count()).toBeGreaterThan(0);
  await page.evaluate(()=>{(window as any).__focusflowYT.fail()});
  const video=page.locator("video");
  await expect.poll(()=>video.evaluate((v:HTMLVideoElement)=>v.readyState)).toBeGreaterThan(0);
  await expect.poll(()=>video.evaluate((v:HTMLVideoElement)=>v.currentTime)).toBeCloseTo(2.5,1);
  await expect(page.locator(".youtube-player")).toHaveCount(0);
});
