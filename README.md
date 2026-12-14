> 当前版本请按 [V1.1 联测说明](V11.md) 启动和验收。以下保留 V1.0 历史说明，端口、渠道及岗位接入以 V1.1 为准。

# 失业自救指南 · 国内免费试点

使用 Node 24、npm 11、Python 3.13。仓库根目录执行下列命令。

```sh
python3 -m venv .venv
.venv/bin/pip install -r api/requirements.txt
npm ci --prefix web
npm ci --prefix mini
npm run build --prefix web
npm run build --prefix mini
.venv/bin/uvicorn api.main:app --port 8168 --no-access-log
```

在另一个终端执行 `npm start --prefix web`，访问 http://localhost:3168 和 http://127.0.0.1:8168/docs 。开发时可用 `npm run dev --prefix web` 替代生产启动。共用界面在 shared，构建前 sync.mjs 会复制到两端，修改共享文件后重新执行 node sync.mjs。两端通过各自 ui.tsx 访问同一 POST /guide。

微信开发者工具导入 mini 目录（产物 mini/dist），使用游客模式，在本地设置关闭合法域名校验，仅模拟器可用回环地址。微信端点击渠道后复制网址到浏览器。真机需替换 mini/src/pages/index/ui.tsx 的回环地址为允许访问的 HTTPS 接口并配置 AppID、合法域名。未上传。

## 联测

启动服务后在根目录运行

```sh
.venv/bin/python -m unittest -v api.test_guide
(cd mini && npx tsc --noEmit)
(cd web && node test.mjs)
```

最后一条依赖本机 Chrome，使用独立会话测试 1360 和 390 像素宽度，截图在 evidence。微信模拟器可按同样步骤手测。

1. 清除数据，仅填杭州，确认首个搜索词为杭州 社会招聘。填入电商运营、Excel、大专、2 年，查看技能迁移的杭州 业务分析。勾选今日行动。
2. 粘贴「大专及以上，2年经验，Excel」应提示初步符合。换成「本科，3年经验，SQL，入职收取押金」应显示年限和学历差距、未填写技能、风险提示和简历建议。
3. 添加联测简称，改为已投递，重新打开确认记录。另一独立浏览器上下文或微信端应无记录。画像页二次确认清除后重新打开，所有记录为空。同一设备同一浏览器配置下共用本地数据，公共设备使用后请清除。
4. api/test_guide.py 的合成输入只在测试进程使用。固定 2026-12-14 验证到期当天有效、前一天过期、仿冒来源和风险拦截。eligible 是未来岗位接入的过滤函数，目前没有岗位库或展示入口。线上渠道仅限 api/main.py 固定白名单，2026-12-14 实测 BOSS直聘、猎聘、前程无忧和举报中心首页 HTTP 200 且标题一致。单个岗位有效期由用户在平台核对。12321 用于不良信息举报，招聘纠纷仍需向对应平台反馈。
5. AI 默认关闭。服务进程可配置 AI_URL（完整 Chat Completions 地址）、AI_MODEL 和 AI_KEY。仅用户勾选且未命中风险时发送词表匹配标签，不发送原始 JD 或画像字段。单测模拟超时，无需外部账号。界面复测可在本地用 AI_URL=http://127.0.0.1:1 AI_MODEL=test AI_KEY=test 启动 API，勾选 AI 后输入正常样本，应回退规则。规则只能初筛，复杂否定、范围、年限上下限和复合条件需人工核对。

## 数据与接口边界

无用户库，画像和去标识 JD 由本地 API 即时计算，不持久化。投递和行动留在设备，JD 只在页面内存中。请勿输入个人信息。POST /guide 拒绝额外字段，无按 ID 查询入口。DELETE /account/me 固定 401，真实鉴权、资源归属检查、级联删除和审计需账号系统上线前补齐。V1.1 匿名统计详见 V11.md。

## 微信与渠道复测

[微信模拟器实测记录](evidence/wechat.md) · [回归输出](evidence/regression.log)。启动 FastAPI 后执行 `npm run build --prefix mini && npm test --prefix mini`。可直接将 mini/dist 导入微信开发者工具，选择游客模式、不使用云服务。测试使用单独的合成数据。

渠道核验记录在 api/channels.json。执行 `.venv/bin/python api/verify_channels.py` 实际访问三家白名单首页，全部返回 200 且标题包含预期名称才更新文件。页面统一使用三家有效记录中最早的核验日期，跨日不会自动刷新。记录仅证明渠道首页当时可访问。
