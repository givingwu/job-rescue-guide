import { chromium } from "playwright";
import assert from "node:assert/strict";
const browser = await chromium.launch({ channel: "chrome" });
try {
  for (const width of [1360, 390]) {
    const p = await browser.newPage({ viewport: { width, height: 900 } });
    p.setDefaultTimeout(12000);
    p.on("pageerror", (e) => console.error(e));
    const click = (t) => p.getByText(t, { exact: false }).first().click();
    const see = (t) => p.getByText(t).first().waitFor();
    const snap = (name) =>
      p.screenshot({
        path: "../evidence/v11-" + width + "-" + name + ".png",
        fullPage: true,
      });
    await p.route(/\/(guide|reports)$/, async (route) => {
      const url = new URL(route.request().url());
      url.port = process.env.PILOT_TEST_PORT || "8170";
      await route.fulfill({ response: await route.fetch({ url: url.href }) });
    });
    const base = "http://127.0.0.1:3168";
    const until = Date.now() + 30000;
    while (true) {
      try {
        const home = await p.request.get(base, { timeout: 3000 });
        const guide = await p.request.post(base + "/guide", {
          data: {},
          timeout: 3000,
        });
        if (home.ok() && guide.ok() && (await guide.json()).paths.length === 3)
          break;
      } catch {}
      if (Date.now() >= until) throw Error("常规预览未在限定时间内就绪");
      await new Promise((resolve) => setTimeout(resolve, 300));
    }
    await p.goto(base, { timeout: 20000 });
    await p.getByText("专业延续").first().waitFor({ timeout: 20000 });
    await click("填写匿名");
    for (const [i, v] of [
      width === 390 ? "上海" : "杭州",
      "电商运营",
      "Excel",
      "2",
    ].entries())
      await p.locator("input").nth(i).fill(v);
    await click("大专");
    await click("保存并");
    await see("演练样本");
    await snap("pilot");
    assert(
      await p.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    );
    await click("一键针对");
    await see("工作经历");
    await click("今日指南");
    await click("标记已投递");
    assert.equal(
      await p.evaluate(() => JSON.parse(localStorage.guide).jobs.length),
      0,
    );
    await click("确认已投递");
    await p.reload();
    await see("已记录投递");
    assert(await p.evaluate(() => JSON.parse(localStorage.guide).jobs[0].demo));
    await click("举报异常");
    await click("收费、押金");
    await see("进入复核");
    await see("仍在扩充");
    assert.equal(await p.locator(".job").count(), 0);
    console.log(width, "passed optimize, confirm, persist, report, hide");
    await p.close();
  }
} finally {
  await browser.close();
}
