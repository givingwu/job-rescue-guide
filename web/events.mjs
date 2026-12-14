import { chromium } from "playwright";
import assert from "node:assert/strict";
const browser = await chromium.launch({ channel: "chrome" });
try {
  const p = await browser.newPage();
  const events = [];
  await p.route("**/events", async (r) => {
    const e = r.request().postDataJSON();
    assert.equal(e.platform, "web");
    assert.equal(e.consent, true);
    assert(!JSON.stringify(e).includes("杭州"));
    events.push(e.kind);
    await r.fulfill({ json: { accepted: true } });
  });
  await p.route("**/guide", async (r) => {
    const response = await r.fetch();
    const payload = await response.json();
    if (r.request().postDataJSON().city === "杭州") {
      payload.jobs = [
        {
          job_id: "synthetic",
          title: "合成",
          company: "仅供端内测试",
          receipt: "f".repeat(64),
          hit: [],
          missing: [],
          hard: {},
          source_url: "https://example.invalid",
        },
      ];
    }
    await r.fulfill({ json: payload });
  });
  p.setDefaultTimeout(12000);
  const tap = (t) => p.getByRole("button", { name: t }).first().click();
  await p.goto("http://127.0.0.1:3168");
  await tap("填写匿名");
  await p.locator("input").first().fill("杭州");
  await tap("保存并");
  await p.locator(".job").waitFor();
  assert.deepEqual(events, []);
  await tap("我的画像");
  await tap("同意匿名统计");
  await tap("保存并");
  await tap("标记已投递");
  const applied = p.waitForRequest(
    (r) => r.url().endsWith("/events") && r.postDataJSON().kind === "apply",
  );
  await tap("确认已投递");
  await applied;
  await tap("投递记录");
  for (const name of ["面试", "录用", "已实际入职"]) {
    const next = p.waitForRequest("**/events");
    await tap(name);
    await next;
  }
  await tap("我的画像");
  await tap("同意匿名统计");
  await tap("保存并");
  await p.locator(".job").waitFor();
  await p.reload();
  await p.locator(".job").waitFor();
  assert.deepEqual(events, [
    "plan",
    "shown",
    "apply",
    "interview",
    "offer",
    "joined",
  ]);
  console.log(
    "PASS Web default off, opt-in funnel, withdrawal and reload",
    events,
  );
} finally {
  await browser.close();
}
