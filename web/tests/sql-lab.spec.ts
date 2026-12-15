import { test, expect, type Page } from "@playwright/test";
import { DatabaseSync } from "node:sqlite";

const password = process.env.FOCUSFLOW_UI_PASSWORD;
test.skip(!password, "Use scripts.run_web_smoke sql-lab.spec.ts");

async function enter(page: Page) {
  await page.goto("/app/");
  await page.getByLabel("Email", {exact:true}).fill("student@example.test");
  await page.getByLabel("密碼", {exact:true}).fill(password!);
  await page.getByRole("button", {name:"登入",exact:true}).click();
  await page.locator("nav").getByRole("button",{name:"我的課程",exact:true}).click();
  await page.getByRole("button",{name:/Synthetic SQL/}).click();
  await page.locator(".course-learning-tabs").getByRole("button",{name:/互動實驗室/}).click();
  await expect(page.getByRole("heading", {name:"SQL 實驗室",exact:true})).toBeVisible();
}

async function tableRows(page: Page, selector: string) {
  return page.locator(selector + " tbody tr").evaluateAll(rows =>
    rows.map(row => [...row.querySelectorAll("td")].map(cell => cell.textContent!.trim())));
}

async function compareSql(page: Page) {
  const db = new DatabaseSync(":memory:");
  try {
    db.exec("CREATE TABLE students(id INTEGER PRIMARY KEY, name TEXT); CREATE TABLE enrollments(id INTEGER PRIMARY KEY, student_id INTEGER, course TEXT);");
    for (const [id,name] of await tableRows(page,".sql-source:nth-child(1)"))
      db.prepare("INSERT INTO students VALUES(?,?)").run(Number(id),name);
    for (const [id,student,course] of await tableRows(page,".sql-source:nth-child(2)"))
      db.prepare("INSERT INTO enrollments VALUES(?,?,?)").run(Number(id),Number(student),course);
    const sql = await page.getByLabel("SQL 語句",{exact:true}).textContent();
    const expected = db.prepare(sql!).all().map(row => Object.values(row).map(value => value === null ? "NULL" : String(value)));
    const actual = await tableRows(page,".sql-result");
    const order = (rows: string[][]) => rows.map(row => JSON.stringify(row)).sort();
    expect(order(actual), sql!).toEqual(order(expected));
  } finally {
    db.close();
  }
}

test("SQL-only course workspace and live query controls match SQLite", async ({page}) => {
  test.setTimeout(90000);
  const errors: string[] = [];
  page.on("pageerror",e=>errors.push(e.message));
  await page.setViewportSize({width:1440,height:1000});
  await enter(page);
  await expect(page.getByText(/河內塔|氣泡排序|二分搜尋|光合作用/)).toHaveCount(0);
  await expect(page.getByRole("button",{name:"生成互動教材",exact:true})).toHaveCount(0);
  await expect(page.getByRole("button",{name:"LEFT JOIN",exact:true})).toHaveAttribute("aria-pressed","true");
  const joins = ["INNER", "LEFT", "RIGHT", "FULL", "CROSS"];
  for (const kind of joins) {
    await page.getByRole("button",{name:kind+" JOIN",exact:true}).click();
    await compareSql(page);
  }
  await page.getByRole("button",{name:/新增無對應學生的選課/}).click();
  await page.getByRole("button",{name:/小宇再選 SQL 進階/}).click();
  for (const kind of joins) {
    await page.getByRole("button",{name:kind+" JOIN",exact:true}).click();
    await compareSql(page);
  }
  await page.getByRole("button",{name:"追蹤選課 105",exact:true}).click();
  await expect(page.locator(".sql-result tr.sql-highlight")).toHaveCount(3);
  await expect(page.locator(".sql-source").nth(0).locator("tr.sql-highlight")).toHaveCount(3);
  await expect(page.locator(".sql-source").nth(1).locator("tr.sql-highlight")).toHaveCount(1);
  await page.getByRole("button",{name:"RIGHT JOIN",exact:true}).click();
  await expect(page.locator(".sql-result tr.sql-highlight")).toHaveCount(1);
  await expect(page.locator(".sql-result tr.sql-highlight")).toContainText("NULL");
  await page.getByRole("button",{name:/小安選修 SQL 基礎/}).click();
  await page.getByRole("button",{name:"LEFT JOIN",exact:true}).click();
  await compareSql(page);
  await page.getByRole("button",{name:"追蹤學生 小宇",exact:true}).click();
  await expect(page.locator(".sql-result tr.sql-highlight")).toHaveCount(2);
  await page.getByRole("button",{name:/ON vs WHERE/}).click();
  await page.getByRole("button",{name:"條件放在 ON",exact:true}).click();
  await compareSql(page);
  await page.getByRole("button",{name:"條件放在 WHERE",exact:true}).click();
  await compareSql(page);
  await page.getByRole("button",{name:/GROUP BY/}).click();
  await page.getByRole("button",{name:"重置資料",exact:true}).click();
  for (const expression of ["COUNT(e.id)", "COUNT(*)"]) {
    await page.getByRole("button",{name:expression,exact:true}).click();
    await compareSql(page);
  }
  await page.getByRole("button",{name:/JOIN 關聯/}).click();
  await page.getByRole("button",{name:"重置資料",exact:true}).click();
  await expect(page.locator(".sql-result")).toContainText("NULL");
  await page.screenshot({path:"../data/releases/sql-lab-desktop.png",animations:"disabled",fullPage:true});
  for (const width of [390,320]) {
    await page.setViewportSize({width,height:844});
    await page.getByRole("button",{name:"INNER JOIN",exact:true}).click();
    await compareSql(page);
    await expect(page.locator(".sql-result")).not.toContainText("NULL");
    expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    await page.getByRole("button",{name:"LEFT JOIN",exact:true}).click();
    await compareSql(page);
  }
  await page.screenshot({path:"../data/releases/sql-lab-mobile.png",animations:"disabled",fullPage:true});
  expect(errors).toEqual([]);
});
