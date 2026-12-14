const assert = require("node:assert/strict");
const events = [];
let app, page, storage, clipboard;
global.wx = {
  getSystemInfoSync: () => ({ platform: "devtools", windowWidth: 375 }),
  getLaunchOptionsSync: () => ({ path: "pages/index/index", query: {} }),
  getStorageSync: () => storage,
  setStorageSync: (key, v) => {
    storage = structuredClone(v);
  },
  removeStorageSync: () => {
    storage = null;
  },
  setClipboardData: ({ data, success }) => {
    clipboard = data;
    success?.({});
  },
  request: ({ url, data, success, fail }) => {
    if (url === "http://127.0.0.1:8168/events") {
      assert.equal(data.platform, "mini");
      assert.equal(data.consent, true);
      assert.deepEqual(Object.keys(data).sort(), [
        "consent",
        "kind",
        "nonce",
        "platform",
      ]);
      events.push(data.kind);
      success({ statusCode: 200, data: { accepted: true } });
      return;
    }
    assert.equal(url, "http://127.0.0.1:8168/guide");
    fetch(url, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(data),
    })
      .then(async (r) =>
        success({ statusCode: r.status, data: await r.json() }),
      )
      .catch(fail);
  },
};
global.App = (a) => (app = a);
global.Page = (p) => (page = p);
global.getApp = () => app;
global.getCurrentPages = () => (page ? [page] : []);
require("./dist/app");
app.onLaunch(wx.getLaunchOptionsSync());
require("./dist/pages/index/index");
page.route = "pages/index/index";
page.setData = (patch, cb) => {
  for (const [k, v] of Object.entries(patch)) {
    const keys = k
        .replace(/\[(\d+)\]/g, ".$1")
        .split(".")
        .filter(Boolean),
      last = keys.pop();
    let obj = page.data;
    for (const key of keys) obj = obj[key] ??= {};
    obj[last] = structuredClone(v);
  }
  cb?.();
};
page.onLoad({});
page.onShow();
page.onReady();
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const nodes = (node = page.data.root) => [
  node,
  ...(node.cn || []).flatMap((x) => nodes(x)),
];
const text = (node = page.data.root) =>
  nodes(node)
    .map((x) => x.v)
    .join("");
async function until(target) {
  for (let i = 0; i < 100; i++) {
    if (text().includes(target)) return;
    await wait(30);
  }
  throw Error(target + " not found in " + text());
}
async function fire(node, type = "tap", value = "") {
  assert(node);
  const target = { id: node.sid, dataset: { sid: node.sid } };
  page.eh({
    type,
    timeStamp: Date.now(),
    currentTarget: target,
    target,
    detail: { value },
  });
  await wait(70);
}
const tap = (s) =>
  fire(nodes().find((n) => n.nn === "14" && text(n).includes(s)));
async function run() {
  await until("专业延续");
  await tap("填写匿名");
  await until("保存并");
  for (const [i, value] of ["杭州", "电商运营", "Excel", "2"].entries())
    await fire(nodes().filter((n) => n.p13)[i], "input", value);
  await tap("大专");
  await tap("保存并");
  await until("杭州 业务分析");
  assert.equal(storage.p.degree, 3);
  console.log("PASS 画像", storage.p);
  await tap("查看全部");
  await until("猎聘");
  for (const [label, url] of [
    ["脉脉", "https://maimai.cn/"],
    ["猎聘", "https://www.liepin.com/"],
    ["国家社会保险公共服务平台", "https://si.12333.gov.cn/"],
  ]) {
    await tap(label);
    await until("已复制");
    assert.equal(clipboard, url);
    console.log("PASS 复制参数", label, clipboard);
  }
  await tap("挑一个方向");
  assert.deepEqual(storage.done, [0]);
  console.log("PASS 清单", storage.done);
  await tap("去分析");
  await fire(
    nodes().find((n) => n.p14?.includes?.("粘贴")),
    "input",
    "合同期一年，表现良好可续签，本科，3年工作经验，Excel和SQL。入职需自行缴纳服装费500元",
  );
  await tap("分析岗位要求");
  await until("经验可能不足");
  assert(!text().includes("年限初步符合"));
  assert(
    text().includes("学历可能不足") &&
      text().includes("缴纳服装费") &&
      !text().includes("简历建议"),
  );
  assert(!JSON.stringify(storage).includes("合同期"));
  console.log("PASS JD", text().split("风险词").pop().split("记录这次")[0]);
  for (const [jd, risk] of [
    ["公司提供货车，月供从工资里扣，签三年", true],
    ["公司免费提供货车，工资代扣社保", false],
  ]) {
    await fire(nodes().find((n) => n.p14?.includes?.("粘贴")), "input", jd);
    await tap("分析岗位要求");
    await until(risk ? "工资代扣车辆月供" : "简历建议");
    assert.equal(text().includes("风险词"), risk);
    assert.equal(text().includes("记录这次机会"), !risk);
  }
  console.log("PASS 车辆月供代扣与社保对照");
  await tap("我的画像");
  assert.deepEqual(events, []);
  await tap("同意匿名统计");
  await tap("保存并");
  await until("杭州 业务分析");
  await wait(150);
  assert.deepEqual(events, ["plan"]);
  await tap("我的画像");
  await tap("同意匿名统计");
  await tap("保存并");
  await until("杭州 业务分析");
  await wait(150);
  assert.deepEqual(events, ["plan"]);
  console.log("PASS 微信匿名统计默认关闭、授权、撤回");
  await tap("我的画像");
  await tap("清除全部");
  await tap("确认清除");
  await until("填写匿名");
  assert.equal(storage, null);
  console.log("PASS 清除");
}
run().then(
  () => process.exit(),
  (e) => {
    console.error(e);
    process.exit(1);
  },
);
