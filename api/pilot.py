from contextlib import closing
import json, re, sqlite3, os, hashlib
from pathlib import Path
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlsplit
from typing import Literal
from pydantic import BaseModel, Field, model_validator
from fastapi import HTTPException

seed = json.loads(Path(__file__).with_name("seed.json").read_text())["channels"]
sources = {x["id"]: x for x in seed}
paths = ["continuation", "transition", "bridge"]
groups = {
    "tech": "产研测",
    "content_ops": "内容运营",
    "general_biz": "行政客服销售",
    None: "通用",
}


def today():
    return datetime.now(timezone(timedelta(hours=8))).date()


def group(text):
    for key, pat in zip(
        groups,
        [
            r"前端|后端|开发|测试|产品|程序|Android|Java|Python|React|iOS|AI应用|研发|软件工程",
            r"运营|内容|新媒体|电商|文案|剪辑|活动",
            r"行政|客服|销售|客户成功|合规|审核",
        ],
    ):
        if re.search(pat, text, re.I):
            return key


def checked(c):
    try:
        date.fromisoformat(c["verified_at"])
        if re.search(r"HTTP 200; title='.+?'", c["verification_evidence"]):
            return c["verified_at"]
    except (KeyError, ValueError, TypeError):
        pass
    return "待核验"


def rank(city, remote, g, roles):
    used = set()
    result = []
    for i, path in enumerate(paths):

        def score(c):
            local = c["cities"] == [city] or (
                (remote or city == "远程") and c["category"] == "remote_flexible"
            )
            return (
                40 * (path in c["applicable_paths"])
                + 30 * local
                + 20 * (groups[g] in c["target_roles"]),
                c["id"] not in used,
                -len(c["target_roles"]),
                -len(c["applicable_paths"]),
            )

        pool = sorted(
            [
                c
                for c in seed
                if c["category"] != "subsidy_training"
                and ("全国" in c["cities"] or city in c["cities"])
                and path in c["applicable_paths"]
            ],
            key=score,
            reverse=True,
        )
        top = next((c for c in pool if c["id"] not in used), pool[0])
        used.add(top["id"])
        picks = [top] + [c for c in pool if c != top][:2]
        if not city or city not in ("上海", "深圳", "杭州", "远程"):
            picks[-1] = (
                sources["jobonline"] if sources["jobonline"] not in picks else picks[-1]
            )
        if i:
            picks.append(sources[["", "smartedu_voc", "si_12333"][i]])
        result.append(
            [
                dict(
                    c,
                    verified_at=checked(c),
                    query=c["search_keywords_template"].format(
                        city=city or "全国", role=roles[i]
                    ),
                )
                for c in picks
            ]
        )
    return result


class JobRecord(BaseModel):
    model_config = {
        "extra": "forbid",
        "str_strip_whitespace": True,
        "str_min_length": 1,
    }
    job_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,64}$")
    title: str
    company: str
    city: Literal["上海", "深圳", "杭州", "远程"]
    role_group: Literal["tech", "content_ops", "general_biz"]
    applicable_path_tags: list[Literal["continuation", "transition", "bridge"]] = Field(
        min_length=1
    )
    salary_min_k: float = Field(ge=0, allow_inf_nan=False)
    salary_max_k: float = Field(ge=0, allow_inf_nan=False)
    min_years: int = Field(ge=0)
    education_req: Literal["不限", "大专", "本科", "硕士"]
    required_skills: list[str] = Field(min_length=1)
    nice_to_have_skills: list[str]
    source_channel_id: str
    source_url: str
    published_at: date
    verified_at: date
    expires_at: date
    status: Literal["active", "expired", "under_review", "removed"]
    report_count: int = Field(ge=0)

    @model_validator(mode="after")
    def validate_job(self):
        c = sources.get(self.source_channel_id)
        u = urlsplit(self.source_url)
        if (
            not c
            or checked(c) == "待核验"
            or c["category"] == "subsidy_training"
            or u.scheme != "https"
            or u.netloc != urlsplit(c["url"]).netloc
            or u.path.rstrip("/") in ("", urlsplit(c["url"]).path.rstrip("/"))
            or any(part in (".", "..") for part in u.path.split("/"))
            or re.search(r"[\\\s]|%2e|%2f|%5c", self.source_url, re.I)
        ):
            raise ValueError("来源不合规")
        if (
            not self.published_at <= self.verified_at <= min(today(), self.expires_at)
            or self.expires_at > self.published_at + timedelta(days=14)
            or self.salary_max_k < self.salary_min_k
        ):
            raise ValueError("时间或薪资范围错误")
        return self


class Report(BaseModel):
    model_config = {"extra": "forbid"}
    job_id: str
    reason: Literal["expired", "fake", "scam_fee", "mismatch"]
    note: str = Field("", max_length=8000)


class Store:
    def __init__(self, file, records=(), demo=False):
        self.file = file
        self.demo = demo
        self.records = {}
        with closing(sqlite3.connect(file)) as db, db:
            db.executescript("""CREATE TABLE IF NOT EXISTS flags(id TEXT PRIMARY KEY,status TEXT,n INTEGER);
   CREATE TABLE IF NOT EXISTS reports(job_id TEXT,reason TEXT,note TEXT,ts TEXT);
   CREATE TABLE IF NOT EXISTS quota(device TEXT,day TEXT,n INTEGER,PRIMARY KEY(device,day));""")
            for row in records:
                j = JobRecord.model_validate(row)
                if j.job_id in self.records or j.job_id.startswith("demo-") != demo:
                    raise ValueError("重复或演练 ID")
                self.records[j.job_id] = j
                db.execute(
                    "INSERT OR IGNORE INTO flags VALUES(?,?,?)",
                    (j.job_id, j.status, j.report_count),
                )
                db.execute(
                    "UPDATE flags SET n=max(n,?) WHERE id=?", (j.report_count, j.job_id)
                )

    def permit(self, device):
        with closing(sqlite3.connect(self.file)) as db, db:
            d = str(today())
            db.execute("DELETE FROM quota WHERE day<>?", (d,))
            return (
                db.execute(
                    "INSERT INTO quota VALUES(?,?,1) ON CONFLICT(device,day) DO UPDATE SET n=n+1 WHERE n<10",
                    (hashlib.sha256(device.encode()).hexdigest(), d),
                ).rowcount
                == 1
            )

    def report(self, r):
        if r.job_id not in self.records:
            raise HTTPException(404, "岗位不存在")
        with closing(sqlite3.connect(self.file)) as db, db:
            row = db.execute(
                "UPDATE flags SET n=n+1,status=CASE WHEN ?='scam_fee' OR n>=1 THEN 'under_review' ELSE status END WHERE id=? AND status='active' RETURNING status",
                (r.reason, r.job_id),
            ).fetchone()
            if not row:
                raise HTTPException(409, "岗位已隐藏")
            note = "、".join(
                dict.fromkeys(
                    re.findall(
                        "押金|收费|虚假|过期|培训贷|扣证|薪资|地点|失效|已招满",
                        r.note[:200],
                    )
                )
            )
            db.execute(
                "INSERT INTO reports VALUES(?,?,?,datetime('now'))",
                (r.job_id, r.reason, note),
            )
            return dict(
                status=row[0],
                message="已收到举报，该岗位已暂时隐藏并进入复核"
                if row[0] == "under_review"
                else "已收到举报",
            )

    def match(self, p, g, risk):
        out = []
        d = today()
        with closing(sqlite3.connect(self.file)) as db, db:
            for j in self.records.values():
                if j.expires_at < d:
                    db.execute(
                        "UPDATE flags SET status='expired' WHERE id=? AND status='active'",
                        (j.job_id,),
                    )
                    continue
                if (
                    risk(
                        "，".join(
                            [
                                j.title,
                                j.company,
                                *j.required_skills,
                                *j.nice_to_have_skills,
                            ]
                        )
                    )
                    or j.report_count >= 2
                ):
                    db.execute(
                        "UPDATE flags SET status='under_review' WHERE id=? AND status='active'",
                        (j.job_id,),
                    )
                    continue
                if (
                    j.status != "active"
                    or j.role_group != g
                    or not (j.city == p.city or (p.remote and j.city == "远程"))
                ):
                    continue
                state, n = db.execute(
                    "SELECT status,n FROM flags WHERE id=?", (j.job_id,)
                ).fetchone()
                if state != "active" or n >= 2:
                    continue

                def test(ok, known=True):
                    return "待确认" if not known else "符合" if ok else "有差距"

                hard = dict(
                    城市="符合",
                    薪资=test((p.floor or 0) <= j.salary_max_k, p.floor is not None),
                    年限=test(
                        (p.years or 0) >= j.min_years,
                        p.years is not None or not j.min_years,
                    ),
                    学历=test(
                        p.degree
                        >= dict(不限=0, 大专=3, 本科=4, 硕士=5)[j.education_req],
                        p.degree or j.education_req == "不限",
                    ),
                )
                hit = [
                    s
                    for s in j.required_skills
                    if re.search(
                        r"(?<![a-z])" + re.escape(s) + r"(?![a-z])",
                        p.role + " " + p.skill,
                        re.I,
                    )
                    and not re.search(
                        r"(?:没有|未掌握|不熟悉|不会|无)\s*" + re.escape(s),
                        p.role + " " + p.skill,
                        re.I,
                    )
                ]
                missing = [s for s in j.required_skills if s not in hit]
                level = (
                    "硬条件有差距"
                    if "有差距" in hard.values()
                    else "补齐后可投"
                    if missing or "待确认" in hard.values()
                    else "高适配"
                )
                out.append(
                    dict(
                        j.model_dump(),
                        report_count=n,
                        hard=hard,
                        hit=hit,
                        missing=missing,
                        level=level,
                        source=sources[j.source_channel_id]["name"],
                        days=(j.expires_at - d).days,
                    )
                )
        return sorted(
            out,
            key=lambda x: (
                x["level"] == "硬条件有差距",
                x["level"] != "高适配",
                -len(x["hit"]),
            ),
        )[:8]


def production():
    records = []
    if file := os.getenv("JOB_MANIFEST"):
        payload = json.loads(Path(file).read_text())
        for r in payload["jobs"]:
            if not payload["authorizations"].get(r["source_channel_id"], "").strip():
                raise ValueError("缺少授权依据")
            records.append(r)
    return Store(os.getenv("JOB_DB", ".pilot.sqlite"), records)
