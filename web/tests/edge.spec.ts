import { test, expect, type Page } from "@playwright/test";

const password = process.env.FOCUSFLOW_UI_PASSWORD;
test.skip(!password, "Use scripts.run_web_smoke edge.spec.ts");

async function login(page: Page) {
  await page.goto("/app/");
  await page.getByLabel("Email", {exact:true}).fill("student@example.test");
  await page.getByLabel("密碼", {exact:true}).fill(password!);
  await page.getByRole("button", {name:"登入",exact:true}).click();
  await expect(page.getByRole("heading",{name:"你好，UI student"})).toBeVisible();
}

async function lesson(page: Page) {
  await page.getByRole("button",{name:"我的課程",exact:true}).first().click();
  await page.getByRole("button",{name:/Synthetic SQL/}).click();
  await page.getByRole("button",{name:/JOIN lesson/}).click();
}

test("new conversation selector stays empty, creates independent chat and restores history", async ({page})=>{
  await login(page);
  await lesson(page);
  const chat=page.getByLabel("課程對話");
  await page.getByLabel("問題（最多 50 字）").fill("LEFT JOIN 保留哪張表？");
  await page.getByRole("button",{name:"提問",exact:true}).click();
  await expect(page.locator(".chat-history .citation").first()).toBeVisible({timeout:90000});
  const first=await chat.inputValue();
  expect(first).not.toBe("");
  await chat.selectOption("");
  await expect(chat).toHaveValue("",{timeout:2000});
  await expect(page.locator(".chat-message")).toHaveCount(0);
  await page.getByLabel("問題（最多 50 字）").fill("沒有配對的欄位填入什麼？");
  await page.getByRole("button",{name:"提問",exact:true}).click();
  await expect(page.locator(".chat-history .citation").first()).toBeVisible({timeout:90000});
  const second=await chat.inputValue();
  expect(second).not.toBe(first);
  await expect(page.locator(".question-bubble")).toHaveCount(1);
  await chat.selectOption(first);
  await expect(page.locator(".question-bubble")).toContainText("LEFT JOIN 保留哪張表？");
  await chat.selectOption(second);
  await expect(page.locator(".question-bubble")).toContainText("沒有配對的欄位填入什麼？");
});

test("sorting generates varied arrangements and always reaches sorted output", async ({page})=>{
  await login(page);
  await page.locator("nav").getByRole("button",{name:"我的課程",exact:true}).click();
  await page.getByRole("button",{name:/Synthetic SQL/}).click();
  await page.locator(".course-learning-tabs").getByRole("button",{name:/互動實驗室/}).click();
  await page.locator(".lab-library").getByRole("button",{name:/氣泡排序/}).click();
  const canvas=page.locator(".lab-canvas");
  const read=()=>canvas.locator(".lab-bar").evaluateAll(bars=>bars.sort((a,b)=>parseFloat((a as HTMLElement).style.left)-parseFloat((b as HTMLElement).style.left)).map(b=>Number(b.textContent)));
  const layouts=new Set([JSON.stringify(await read())]);
  for(let i=0;i<6;i++){
    await canvas.getByRole("button",{name:"重新排列"}).click();
    await expect(canvas.locator(".lab-counter")).toContainText(/^0 /);
    layouts.add(JSON.stringify(await read()));
  }
  expect(layouts.size).toBeGreaterThanOrEqual(4);
  const slider=canvas.getByRole("slider",{name:"動畫進度"});
  await slider.fill((await slider.getAttribute("max"))!);
  expect(await read()).toEqual([14,22,38,51,64,85]);
});

test("320px phone: all playback controls remain inside the canvas", async ({page})=>{
  await login(page);
  await page.locator("nav").getByRole("button",{name:"我的課程",exact:true}).click();
  await page.getByRole("button",{name:/Synthetic SQL/}).click();
  await page.locator(".course-learning-tabs").getByRole("button",{name:/互動實驗室/}).click();
  await page.setViewportSize({width:320,height:740});
  const canvas=page.locator(".lab-canvas");
  await canvas.getByRole("slider",{name:/圓盤數量/}).fill("7");
  await canvas.getByRole("slider",{name:"動畫進度"}).fill("127");
  const fit=await canvas.evaluate(el=>{
    const bounds=el.getBoundingClientRect();
    return [...el.querySelectorAll(".lab-transport-row button,.lab-transport-row select")].map(control=>{
      const rect=control.getBoundingClientRect();
      return {name:control.getAttribute("aria-label"),fits:rect.left>=bounds.left&&rect.right<=bounds.right};
    });
  });
  expect(fit.every(c=>c.fits),JSON.stringify(fit)).toBe(true);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(320);
  await page.screenshot({path:"../data/releases/lab-edge-mobile.png",animations:"disabled",fullPage:true});
});

test("media grant renewal retries transient failure and preserves playback position", async ({page})=>{
  await login(page);
  let grants=0;
  await page.route("**/web-media",async route=>{
    grants++;
    if(grants===2){
      await route.fulfill({status:503,json:{detail:{code:"temporary_unavailable"}}});
      return;
    }
    const response=await route.fetch();
    if(!response.ok()){await route.fulfill({response});return;}
    const payload=await response.json();
    if(grants===1) payload.expires_at=Math.floor(Date.now()/1000)+60;
    await route.fulfill({response,json:payload});
  });
  await lesson(page);
  const video=page.locator("video").first();
  await expect.poll(()=>video.evaluate(v=>(v as HTMLVideoElement).readyState)).toBeGreaterThan(0);
  await page.locator(".transcript button").first().click();
  await expect.poll(()=>video.evaluate(v=>(v as HTMLVideoElement).currentTime)).toBeGreaterThanOrEqual(2);
  await video.evaluate(v=>{(v as HTMLVideoElement).currentTime=8;});
  await expect.poll(()=>video.evaluate(v=>(v as HTMLVideoElement).currentTime)).toBeCloseTo(8,1);
  const previousSrc=await video.evaluate(v=>(v as HTMLVideoElement).currentSrc);
  await expect.poll(()=>grants,{timeout:20000}).toBeGreaterThanOrEqual(3);
  await expect.poll(()=>video.evaluate(v=>(v as HTMLVideoElement).currentSrc)).not.toBe(previousSrc);
  await expect.poll(()=>video.evaluate(v=>(v as HTMLVideoElement).readyState)).toBeGreaterThan(0);
  await expect.poll(()=>video.evaluate(v=>(v as HTMLVideoElement).seeking)).toBe(false);
  await expect.poll(()=>video.evaluate(v=>(v as HTMLVideoElement).currentTime),{timeout:5000}).toBeCloseTo(8,0);
});

test("cross-video citations switch player and transcript to the referenced lesson", async ({page})=>{
  test.skip(process.env.FOCUSFLOW_UI_EDGE_VIDEOS!=="1","Requires the second indexed video");
  await login(page);
  await lesson(page);
  const original=page.locator("video").first();
  await expect.poll(()=>original.evaluate(v=>(v as HTMLVideoElement).readyState)).toBeGreaterThan(0);
  await original.evaluate(v=>{(v as HTMLVideoElement).currentTime=8;});
  await page.getByRole("button",{name:"新對話",exact:true}).click();
  await page.getByLabel("問題（最多 50 字）").fill("二分搜尋需要什麼條件？");
  await page.getByRole("button",{name:"提問",exact:true}).click();
  const citation=page.locator(".chat-history .citation").filter({hasText:"Binary search lesson"}).first();
  await expect(citation).toBeVisible({timeout:90000});
  await citation.click();
  await expect(page.getByRole("heading",{name:"Binary search lesson",exact:true})).toBeVisible();
  await expect(page.locator(".transcript")).toContainText("二分搜尋需要已排序的資料");
  await expect(page.locator(".transcript")).not.toContainText("LEFT JOIN");
  await expect.poll(()=>page.locator("video").first().evaluate(v=>(v as HTMLVideoElement).readyState)).toBeGreaterThan(0);
  await expect.poll(()=>page.locator("video").first().evaluate(v=>(v as HTMLVideoElement).currentTime)).toBeCloseTo(12,0);
});

test("after more than thirty conversations, newest opens and earlier history is reachable", async ({page})=>{
  const auth=await page.request.post("/auth/login",{data:{email:"student@example.test",password,role:"student"}});
  expect(auth.ok()).toBe(true);
  const headers={Authorization:"Bearer "+(await auth.json()).access_token};
  const courses=await page.request.get("/courses",{headers});
  const id=(await courses.json()).items[0].id;
  const endpoint="/courses/"+id+"/conversations";
  const ids:number[]=[];
  for(let i=0;i<32;i++){
    const created=await page.request.post(endpoint,{headers});
    expect(created.status()).toBe(201);
    ids.push((await created.json()).id);
  }
  await login(page);
  await lesson(page);
  const chat=page.getByLabel("課程對話");
  await expect(chat).toHaveValue(String(ids.at(-1)),{timeout:3000});
  const older=page.getByRole("button",{name:"載入較早對話"});
  await older.click();
  await chat.selectOption(String(ids[0]));
  await expect(chat).toHaveValue(String(ids[0]));
  await page.getByRole("button",{name:"新對話",exact:true}).click();
  await expect.poll(async()=>Number(await chat.inputValue())).toBeGreaterThan(ids.at(-1)!);
  await expect(chat.locator("option:checked")).toContainText("對話 #");
});

test("recover pending streaming result, avoid duplicated questions, and retry failed study generation", async ({page})=>{
  await login(page);
  await lesson(page);
  await page.getByRole("button",{name:"新對話",exact:true}).click();
  let sent=0, recovered=0;
  await page.route("**/messages/stream",async route=>{
    sent++;
    const response=await route.fetch();
    const lines=(await response.text()).trim().split("\n").map(line=>JSON.parse(line));
    const final=lines.find(event=>event.type==="final");
    expect(final.message.status).toBe("answered");
    // Reproduce a reconnect that initially sees the already-registered message as pending.
    await route.fulfill({response,body:JSON.stringify({type:"final",message:{...final.message,status:"pending",answer:null,citations:[]}})+"\n"});
  });
  page.on("response",response=>{
    if (/\/messages\/\d+$/.test(new URL(response.url()).pathname) && response.request().method()==="GET" && response.ok()) recovered++;
  });
  await page.getByLabel("問題（最多 50 字）").fill("LEFT JOIN 保留哪張表？");
  await page.getByRole("button",{name:"提問",exact:true}).click();
  await expect(page.locator(".chat-history .citation").first()).toBeVisible({timeout:90000});
  expect(sent).toBe(1);
  expect(recovered).toBeGreaterThan(0);
  await expect(page.locator(".question-bubble")).toHaveCount(1);
  let failures=0;
  await page.route("**/study/plain",async route=>{
    if(failures++===0) await route.fulfill({status:503,json:{detail:{code:"provider_unavailable"}}});
    else await route.continue();
  });
  await page.getByRole("button",{name:"白話解說",exact:true}).click();
  await expect(page.locator(".study-error")).toContainText("AI 服務暫時無法連線");
  await page.getByRole("button",{name:"重新生成",exact:true}).click();
  await expect(page.locator(".study-explanation")).toBeVisible({timeout:90000});
  expect(failures).toBe(2);
});

test("long conversations open at the latest answer and keep earlier history available", async ({page})=>{
  const auth=await page.request.post("/auth/login",{data:{email:"student@example.test",password,role:"student"}});
  expect(auth.ok()).toBe(true);
  const headers={Authorization:"Bearer "+(await auth.json()).access_token};
  const courses=await page.request.get("/courses",{headers});
  const id=(await courses.json()).items[0].id;
  const endpoint="/courses/"+id+"/conversations";
  const created=await page.request.post(endpoint,{headers});
  const conv=(await created.json()).id;
  // Generate one real answer, then replicate it in a browser history fixture
  // to test scrolling without exhausting the real LLM question quota.
  const actual=await page.request.post(endpoint+"/"+conv+"/messages",{headers,data:{question:"LEFT JOIN 是什麼？"}});
  const answer=await actual.json();
  expect(answer.status).toBe("answered");
  await page.route("**/conversations/"+conv+"/messages?before=0",async route=>{
    const result=await route.fetch();
    await route.fulfill({response:result,json:{items:Array.from({length:12},(_,i)=>({...answer,id:answer.id+i,question:"測試長對話 "+(i+1)})).reverse(),next_cursor:null}});
  });
  await login(page);
  await lesson(page);
  await expect(page.locator(".question-bubble")).toHaveCount(12);
  const history=page.locator(".chat-history");
  await expect.poll(()=>history.evaluate(el=>el.scrollHeight-el.clientHeight-el.scrollTop)).toBeLessThan(4);
  await history.evaluate(el=>{el.scrollTop=0;});
  await expect.poll(()=>history.evaluate(el=>el.scrollTop)).toBeLessThan(4);
  await expect(history.locator(".question-bubble").first()).toContainText("測試長對話 1");
});
