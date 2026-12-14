import { chromium } from "playwright";
import assert from "node:assert/strict";
const browser = await chromium.launch({ channel: "chrome" });
try {
  for (const width of [1360, 390]) {
    const p = await browser.newPage({ viewport: { width, height: 900 } });
    p.setDefaultTimeout(5000);
    p.on("pageerror", (e) => console.error(e));
    const click = (t) => p.getByText(t, { exact: false }).first().click();
    const see = (t) => p.getByText(t).first().waitFor();
    const snap = (name) =>
      p.screenshot({
        path: "../evidence/v11-" + width + "-" + name + ".png",
        fullPage: true,
      });
    await p.goto("http://127.0.0.1:3169");
    await see("专业延续");
    await snap("home");
    assert(
      await p.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    );
    await click("填写匿名");
    for (const [i, v] of ["杭州", "电商运营", "Excel", "2"].entries())
      await p.locator("input").nth(i).fill(v);
    await click("大专");
    await click("保存并");
    await see("杭州 业务分析");
    await click("挑一个方向");
    await click("去分析");
    await p
      .locator("textarea")
      .fill("本科及以上，3年经验，熟练使用Excel和SQL。需缴纳押金");
    await click("分析岗位要求");
    await see("经验可能不足");
    await see("风险词");
    await snap("jd");
    for (const phrase of [
      "入职需提交身份证原件由公司统一保管",
      "入职需自行缴纳服装费500元",
      "需先交费300元",
      "与公司签订贷款协议购车跑货运，车辆挂靠公司名下",
      "公司提供货车，月供从工资里扣，签三年",
    ]) {
      await p.locator("textarea").fill(phrase);
      await click("分析岗位要求");
      await see("风险词");
      assert.equal(await p.getByText("记录这次机会").count(), 0);
    }
    await p
      .locator("textarea")
      .fill("合同期一年，表现良好可续签，需3年工作经验。无需先交费");
    await click("分析岗位要求");
    await see("经验可能不足");
    assert.equal(await p.getByText("风险词").count(), 0);
    assert.equal(await p.getByText("年限初步符合").count(), 0);
    await p.locator("textarea").fill("公司免费提供货车，工资代扣社保");
    await click("分析岗位要求");
    await see("记录这次机会");
    assert.equal(await p.getByText("风险词").count(), 0);
    console.log(width, "PASS vehicle payroll risk and social insurance control");
    await click("记录这次");
    await p.locator("input").fill("联测 / 运营");
    await click("添加记录");
    await click("已投递");
    await p.reload();
    await see("已完成 1");
    await click("投递记录");
    assert.equal(await p.locator(".choices .active").innerText(), "已投递");
    const other = await browser.newPage();
    await other.goto(p.url());
    await other.getByText("专业延续").waitFor();
    assert.equal(
      await other.evaluate(() => localStorage.getItem("guide")),
      null,
    );
    await other.close();
    await click("我的画像");
    await click("清除全部");
    await click("确认清除");
    await see("专业延续");
    assert.equal(await p.evaluate(() => localStorage.getItem("guide")), null);
    console.log(width, "passed");
    await p.close();
  }
} finally {
  await browser.close();
}
