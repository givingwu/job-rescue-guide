import { useEffect, useState, useRef } from "react";
import {
  V,
  B,
  Field,
  Link,
  request,
  copyText,
  read,
  save,
  platform,
} from "./ui";

const blank = {
  city: "",
  role: "",
  skill: "",
  years: "",
  degree: 0,
  floor: "",
  target: "",
  remote: false,
  stay: false,
};
const initial = {
  device: "",
  analytics: "",
  submittedAt: 0,
  p: blank,
  day: "",
  done: [] as number[],
  jobs: [] as {
    jobId?: string;
    demo?: boolean;
    applied?: string;
    name: string;
    status: string;
    date: string;
  }[],
};
const tasks = [
  "挑一个方向，收藏一份真实职位描述",
  "对照岗位要求，改好一条简历经历",
  "完成一次投递，记下进展",
];
const tabs = ["今日指南", "岗位分析", "投递记录", "我的画像"];
const today = () => new Date(Date.now() + 28800000).toISOString().slice(0, 10);
export default function Guide() {
  const [s, set] = useState(initial),
    [p, edit] = useState(blank),
    [tab, go] = useState(0),
    [data, show] = useState<any>(),
    [jd, type] = useState(""),
    [name, label] = useState(""),
    [error, warn] = useState(""),
    [busy, wait] = useState(false),
    [confirm, ask] = useState(false),
    [agree, allow] = useState(false),
    [result, report] = useState<any>();
  const seq = useRef(0);
  const allowed = useRef("");
  const queue = useRef(Promise.resolve());
  const submission = useRef(0);
  const sentPlan = useRef(false);
  function emit(kind: string, extra: Record<string, unknown> = {}) {
    const nonce = allowed.current;
    if (!nonce || !submission.current || data?.demo) return;
    queue.current = queue.current
      .then(async () => {
        if (allowed.current !== nonce) return;
        await request(
          { consent: true, platform, nonce, kind, ...extra },
          "events",
        );
      })
      .catch(() => {
        if (allowed.current === nonce) tell("匿名统计未同步，本机记录不受影响");
      });
  }
  useEffect(() => {
    if (
      !data ||
      data.demo ||
      tab !== 0 ||
      !submission.current ||
      !allowed.current
    )
      return;
    const started = submission.current;
    const timer = setTimeout(() => {
      if (!sentPlan.current) {
        emit("plan");
        sentPlan.current = true;
      }
      for (const j of data.jobs)
        if (j.receipt) {
          emit("shown", {
            job: j.job_id,
            receipt: j.receipt,
            elapsed_ms: Math.max(0, Date.now() - started),
          });
        }
    }, 0);
    return () => clearTimeout(timer);
  }, [data, tab]);
  const [expanded, expand] = useState<string[]>([]);
  const [notice, tell] = useState("");
  const [flag, choose] = useState("");
  const [pending, mark] = useState("");
  async function flagJob(job_id: string, reason: string) {
    try {
      const r = await request({ job_id, reason }, "reports");
      choose("");
      tell(r.message);
      await load(s.p);
    } catch {
      tell("提交失败或岗位已隐藏，请核对列表。");
      await load(s.p);
    }
  }
  function optimize(j: any) {
    const text =
      j.education_req +
      "，" +
      j.min_years +
      "年经验，" +
      j.salary_min_k +
      "-" +
      j.salary_max_k +
      "K，" +
      j.required_skills.join("，");
    type(text);
    switchTab(1);
    load(s.p, text, agree);
  }

  function update(x: typeof initial) {
    set(x);
    try {
      save(x);
    } catch {
      warn("设备存储不可用，请勿依赖刷新后的记录。");
    }
  }
  async function load(profile = blank, job = "", consent = false) {
    const id = ++seq.current;
    wait(true);
    warn("");
    try {
      const r = await request({
        ...profile,
        device: s.device || "anonymous",
        floor: profile.floor ? Number(profile.floor) : null,
        target: profile.target ? Number(profile.target) : null,
        years: profile.years === "" ? null : Number(profile.years),
        jd: job,
        consent,
      });
      if (id !== seq.current) return;
      show(r);
      report(job ? r : null);
    } catch {
      if (id === seq.current)
        warn("暂时无法分析，请检查服务连接与输入后重试。");
    } finally {
      if (id === seq.current) wait(false);
    }
  }
  useEffect(() => {
    let x = initial;
    try {
      x = read() || initial;
    } catch {}
    if (x.day !== today()) x = { ...x, day: today(), done: [] };
    allowed.current = x.analytics || "";
    if (x.analytics) submission.current = x.submittedAt || 0;
    set(x);
    edit({ ...blank, ...x.p });
    load(x.p);
  }, []);
  const done = s.day === today() ? s.done : [];
  function switchTab(i: number) {
    tell("");
    mark("");
    choose("");
    go(i);
    ask(false);
    warn("");
    if (i === 3) edit({ ...blank, ...s.p });
  }
  const profile = !!(
    s.p.city ||
    s.p.role ||
    s.p.skill ||
    s.p.degree ||
    s.p.years
  );
  return (
    <V className="shell">
      <V className="header">
        <V className="brand">
          <V className="logo">芽</V>失业自救指南
        </V>
        <V className="nav">
          {tabs.map((t, i) => (
            <B
              key={t}
              className={tab === i ? "active" : "plain"}
              onClick={() => switchTab(i)}
            >
              {t}
            </B>
          ))}
        </V>
      </V>
      {error && (
        <V className="alert">
          {error}
          <B className="plain" onClick={() => load(s.p)}>
            重新连接
          </B>
        </V>
      )}
      {tab === 0 && (
        <>
          <V className="hero">
            <V className="art">
              <V className="sun" />
              <V className="peak" />
              <V className="hill" />
              <V className="front" />
              <V className="road" />
              {[1, 2, 3, 4, 5].map((n) => (
                <V key={n} className={"tree t" + n} />
              ))}
              <V className="birds">⌒ ︵</V>
            </V>
            <V className="intro">
              <V className="tag">
                ●　免费试点　 /　 {data ? "规则模式" : "连接中"}
              </V>
              <V className="title">慢慢来，今天走一步。</V>
              <V className="sub">
                {profile
                  ? [s.p.city, s.p.role, s.p.skill]
                      .filter(Boolean)
                      .join(" · ") || "画像已保存"
                  : "从熟悉的事开始，找下一个方向。"}
              </V>
              <B className="primary" onClick={() => switchTab(3)}>
                {profile ? "调整我的画像" : "填写匿名画像"}　→
              </B>
            </V>
          </V>
          <V className="heading">
            三个求职方向<V className="small">搜索建议 · 非在招岗位</V>
          </V>
          <V className="grid">
            {data?.paths.map((x: any, i: number) => (
              <V key={x.title} className={"card route r" + i}>
                <V className="row">
                  <V className="icon">{["↗", "⇄", "◷"][i]}</V>
                  <V className="bold">{x.title}</V>
                </V>
                <V className="desc">{x.desc}</V>
                <V className="query">
                  搜　
                  {!s.p.role && !i && (!s.p.city || s.p.skill)
                    ? "城市 + 原岗位名称"
                    : x.query}
                </V>
                {x.channels.map((c: any, n: number) =>
                  n === 0 ||
                  expanded.includes(x.title) ||
                  c.category === "subsidy_training" ? (
                    <V className="resource" key={c.id}>
                      <Link url={c.url}>{c.name}</Link>
                      <V className="small">{c.query}</V>
                      <B
                        className="plain"
                        onClick={async () => {
                          try {
                            await copyText(c.query);
                            tell("已复制 " + c.query);
                          } catch {
                            tell("请手动复制搜索词");
                          }
                        }}
                      >
                        复制搜索词
                      </B>
                      <V className="small">首页核验 · {c.verified_at}</V>
                      {expanded.includes(x.title) && (
                        <V className="small">
                          {c.pitfall_tips} {c.verification_evidence}
                        </V>
                      )}
                    </V>
                  ) : null,
                )}
                <B
                  className="plain"
                  onClick={() =>
                    expand(
                      expanded.includes(x.title)
                        ? expanded.filter((t) => t !== x.title)
                        : [...expanded, x.title],
                    )
                  }
                >
                  {expanded.includes(x.title)
                    ? "收起渠道"
                    : "查看全部 " + x.channels.length + " 个渠道及核验依据"}
                </B>
              </V>
            ))}
          </V>
          <V className="small note">
            请在平台确认发布日期、招聘状态和结算方式。
          </V>
          {data?.notice && <V className="alert">{data.notice}</V>}
          {notice && <V className="query">{notice}</V>}
          {data?.fallback && (
            <V className="card">
              {data.fallback}
              <B className="plain" onClick={() => switchTab(1)}>
                粘贴岗位分析 →
              </B>
            </V>
          )}
          {data?.jobs.map((j: any) => (
            <V className="card job" key={j.job_id}>
              <V className="bold">
                {data.demo ? "演练样本 · 仅模拟投递" : "核验岗位"}　{j.title} ·{" "}
                {j.company}
              </V>
              <V className="query">
                {j.level}　{j.city} · {j.salary_min_k}–{j.salary_max_k}K ·{" "}
                {j.min_years} 年 · {j.education_req}
              </V>
              <V>
                命中技能 · {j.hit.join("、") || "暂无"}　待补证据 ·{" "}
                {j.missing.join("、") || "无"}
              </V>
              <V>
                {Object.keys(j.hard)
                  .map((k) => k + " " + j.hard[k])
                  .join(" · ")}
              </V>
              <V className="small">
                {j.source} · {j.verified_at} {data.demo ? "模拟核验" : "核验"} ·{" "}
                {j.days ? "剩余 " + j.days + " 天" : "今日到期"}
              </V>
              {data.demo ? (
                <V className="small">演练数据，无真实岗位链接</V>
              ) : (
                <Link url={j.source_url}>查看原始岗位</Link>
              )}
              <V className="choices">
                <B className="primary" onClick={() => optimize(j)}>
                  一键针对该岗优化简历
                </B>
                <B
                  className="plain"
                  disabled={s.jobs.some(
                    (a) => a.jobId === j.job_id && !!a.applied,
                  )}
                  onClick={() => {
                    if (pending !== j.job_id) return mark(j.job_id);
                    if (j.receipt && !data.demo)
                      emit("apply", { job: j.job_id });
                    update({
                      ...s,
                      jobs: [
                        {
                          name:
                            (data.demo ? "演练 · " : "") +
                            j.company +
                            " / " +
                            j.title,
                          jobId: j.job_id,
                          demo: data.demo,
                          applied: today(),
                          date: today(),
                          status: "已投递",
                        },
                        ...s.jobs,
                      ],
                    });
                    mark("");
                  }}
                >
                  {s.jobs.some((a) => a.jobId === j.job_id && !!a.applied)
                    ? "已记录投递"
                    : pending === j.job_id
                      ? "确认已投递"
                      : "标记已投递"}
                </B>
                <B
                  className="danger"
                  onClick={() => choose(flag === j.job_id ? "" : j.job_id)}
                >
                  举报异常
                </B>
              </V>
              {flag === j.job_id && (
                <V className="choices">
                  {[
                    "已招满或失效",
                    "虚假招聘",
                    "收费、押金、培训贷或扣证",
                    "薪资或地点严重不符",
                  ].map((v, i) => (
                    <B
                      className="plain"
                      key={v}
                      onClick={() =>
                        flagJob(
                          j.job_id,
                          ["expired", "fake", "scam_fee", "mismatch"][i],
                        )
                      }
                    >
                      {v}
                    </B>
                  ))}
                </V>
              )}
            </V>
          ))}
          <V className="heading">
            今日行动<V className="small">已完成 {done.length} / 3</V>
          </V>
          <V className="card list">
            {tasks.map((t, i) => (
              <V key={t} className="line">
                <B
                  className={done.includes(i) ? "finished" : "task"}
                  onClick={() =>
                    update({
                      ...s,
                      day: today(),
                      done: done.includes(i)
                        ? done.filter((n) => n !== i)
                        : [...done, i],
                    })
                  }
                >
                  {done.includes(i) ? "☑" : "□"}　{t}
                </B>
                {i > 0 && (
                  <B className="plain" onClick={() => switchTab(i)}>
                    {i === 1 ? "去分析" : "去记录"} →
                  </B>
                )}
              </V>
            ))}
          </V>
        </>
      )}
      {tab === 3 && (
        <V className="card form">
          <V className="heading">匿名求职画像</V>
          {!data?.demo && (
            <>
              <B
                className="plain"
                onClick={() => {
                  const analytics = s.analytics
                    ? ""
                    : Array.from({ length: 32 }, () =>
                        Math.floor(Math.random() * 16).toString(16),
                      ).join("");
                  allowed.current = analytics;
                  sentPlan.current = false;
                  submission.current = 0;
                  update({ ...s, analytics, submittedAt: 0 });
                }}
              >
                {s.analytics ? "☑" : "□"} 同意匿名统计
              </B>
              <V className="small">
                自愿参加 30
                天求职成效统计。保存画像后按本端随机码去重，记录方案、推荐耗时、岗位编号及投递和入职反馈，不发送画像或岗位描述原文。关闭后停止发送，历史统计保留。拒绝不影响使用。
              </V>
            </>
          )}
          <V className="desc">
            全部选填。画像与行动仅保存在本设备，画像会发往分析服务即时处理。请勿填写姓名、电话或证件号。
          </V>
          {(["city", "role", "skill", "years", "floor", "target"] as const).map(
            (k, i) => (
              <V key={k} className="field">
                {
                  [
                    "意向城市",
                    "过去的岗位",
                    "擅长的技能",
                    "工作年限（整数）",
                    "月薪底线（K）",
                    "期望月薪（K）",
                  ][i]
                }
                <Field
                  maxLength={[40, 60, 200, 2, 5, 5][i]}
                  value={p[k]}
                  placeholder={
                    [
                      "例 杭州",
                      "例 电商运营",
                      "例 Excel、数据分析",
                      "例 3",
                      "例 8",
                      "例 12",
                    ][i]
                  }
                  change={(v: string) => edit({ ...p, [k]: v })}
                />
              </V>
            ),
          )}
          <B
            className="plain"
            onClick={() => edit({ ...p, remote: !p.remote })}
          >
            {p.remote ? "☑" : "□"} 接受远程
          </B>
          <B className="plain" onClick={() => edit({ ...p, stay: !p.stay })}>
            {p.stay ? "☑" : "□"} 暂不接受转行
          </B>
          <V className="field">学历</V>
          <V className="choices">
            {["暂不填", "高中", "中专", "大专", "本科", "硕士", "博士"].map(
              (d, i) => (
                <B
                  key={d}
                  className={p.degree === i ? "active" : "plain"}
                  onClick={() => edit({ ...p, degree: i })}
                >
                  {d}
                </B>
              ),
            )}
          </V>
          <B
            className="primary"
            onClick={() => {
              if (!/^\d{0,2}$/.test(p.years) || Number(p.years) > 80)
                return warn("年限请填 0 至 80 的整数或留空。");
              if (
                [p.floor, p.target].some(
                  (v) => v && (!/^\d{1,3}(\.\d)?$/.test(v) || Number(v) > 999),
                )
              )
                return warn("薪资请填 0 至 999 K 或留空");
              switchTab(0);
              show(null);
              submission.current = Date.now();
              load(p);
              update({
                ...s,
                p,
                submittedAt: allowed.current ? submission.current : 0,
              });
            }}
          >
            保存并查看方向 →
          </B>
          <B
            className="danger"
            onClick={() => {
              if (!confirm) return ask(true);
              try {
                save(null);
              } catch {
                return warn("清除失败，请检查存储权限。");
              }
              allowed.current = "";
              sentPlan.current = false;
              submission.current = 0;
              set(initial);
              edit(blank);
              type("");
              label("");
              allow(false);
              report(null);
              show(null);
              mark("");
              choose("");
              expand([]);
              switchTab(0);
              load();
            }}
          >
            {confirm
              ? "确认清除画像、行动、投递与当前分析？"
              : "清除全部本地数据"}
          </B>
        </V>
      )}
      {tab === 1 && (
        <V className="card form">
          <V className="heading">岗位分析</V>
          <V className="desc">
            粘贴已去除联系方式的职位描述，最多 10000 字。仅提交时发送
            JD，不保存原文。{result?.mode || "规则模式"}
          </V>
          <Field
            long
            maxLength={10000}
            placeholder="粘贴岗位职责和任职要求，例如本科及以上，3 年经验，熟练使用 Excel…"
            value={jd}
            change={(v: string) => {
              if (busy) {
                seq.current++;
                wait(false);
              }
              type(v);
              report(null);
            }}
          />
          {data?.ai && (
            <B
              className="plain"
              onClick={() => {
                if (!agree && !s.device)
                  update({
                    ...s,
                    device:
                      "dev_" +
                      Date.now() +
                      "_" +
                      Math.random().toString(36).slice(2),
                  });
                allow(!agree);
              }}
            >
              {agree ? "☑" : "□"} 使用 AI 深度分析，同意向配置的 AI
              服务发送预设技能与岗位标签、候选编号与匹配摘要，匿名设备每日限 10
              次。 获取简历建议
            </B>
          )}
          <B
            className="primary"
            disabled={busy || !jd.trim()}
            onClick={() => load(s.p, jd, agree)}
          >
            {busy ? "分析中…" : "分析岗位要求 →"}
          </B>
          {result && (
            <V>
              {result.risk.length > 0 && (
                <V className="alert">
                  风险词「{result.risk.join("、")}
                  」请暂停操作，核实企业，切勿转账。
                </V>
              )}
              <V className="heading">硬条件与差距</V>
              <V className="small">
                仅按关键词初筛，未填写不代表不具备。请人工核对年限范围、专业与证书。
              </V>
              {result.checks.length ? (
                result.checks.map((v: string, i: number) => (
                  <V key={i} className="check">
                    {v}
                  </V>
                ))
              ) : (
                <V className="check">没有识别出明确条件，请向招聘方确认。</V>
              )}
              {!result.risk.length && (
                <>
                  <V className="heading">简历建议</V>
                  <V className="query">{result.tip}</V>
                  <B className="plain" onClick={() => switchTab(2)}>
                    记录这次机会 →
                  </B>
                </>
              )}
            </V>
          )}
        </V>
      )}
      {tab === 2 && (
        <V className="card form">
          <V className="heading">投递记录 · {s.jobs.length}</V>
          <V className="desc">
            用简称记录公司和岗位，手动更新进展。仅本机可见。
          </V>
          <Field
            maxLength={80}
            placeholder="公司简称 / 岗位"
            value={name}
            change={label}
          />
          <B
            className="primary"
            disabled={!name.trim()}
            onClick={() => {
              update({
                ...s,
                jobs: [
                  { name: name.trim(), status: "待投递", date: today() },
                  ...s.jobs,
                ],
              });
              label("");
            }}
          >
            ＋ 添加记录
          </B>
          {!s.jobs.length && (
            <V className="query">还没有记录，看到感兴趣的机会就先记下来。</V>
          )}
          {s.jobs.map((j, i) => (
            <V key={i} className="check">
              <V className="bold">{j.name}</V>
              <V className="small">更新于 {j.date}</V>
              <V className="choices">
                {[
                  "待投递",
                  "已投递",
                  "面试",
                  "录用",
                  "已实际入职",
                  "结束",
                  "删除",
                ].map((status) => (
                  <B
                    key={status}
                    className={status === j.status ? "active" : "plain"}
                    onClick={() => {
                      if (!j.demo && j.status !== status) {
                        if (status === "面试" && j.applied && j.jobId)
                          emit("interview", { job: j.jobId });
                        if (status === "录用") emit("offer");
                        if (status === "已实际入职")
                          emit("joined", {
                            source:
                              j.jobId && j.applied ? "platform" : "external",
                          });
                        if (status === "结束") emit("feedback");
                      }
                      update({
                        ...s,
                        jobs:
                          status === "删除"
                            ? s.jobs.filter((_, n) => n !== i)
                            : s.jobs.map((a, n) =>
                                n === i ? { ...a, status, date: today() } : a,
                              ),
                      });
                    }}
                  >
                    {status}
                  </B>
                ))}
              </V>
            </V>
          ))}
        </V>
      )}
      <V className="footer">
        求职防骗　拒绝押金、刷单和培训贷。遇可疑招聘请留证并向平台举报。
        <Link url="https://www.12321.cn/">举报不良信息</Link>
      </V>
    </V>
  );
}
