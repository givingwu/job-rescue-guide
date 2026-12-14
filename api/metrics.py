"""Opt-in only. Local preview traffic stays separate from public cohorts."""

from contextlib import closing
from datetime import date, timedelta
import hashlib, hmac, json, secrets, sqlite3, statistics, sys
from typing import Literal
from fastapi import HTTPException
from pydantic import BaseModel, Field, model_validator
from . import pilot

key = secrets.token_bytes(32)


def proof(job):
    return hmac.digest(key, (str(pilot.today()) + ":" + job).encode(), "sha256").hex()


class Event(BaseModel):
    model_config = {"extra": "forbid", "strict": True}
    consent: bool
    platform: Literal["web", "mini"]
    nonce: str = Field(pattern="^[a-f0-9]{32}$")
    kind: Literal["plan", "shown", "apply", "interview", "offer", "joined", "feedback"]
    job: str = Field("", pattern="^[A-Za-z0-9_-]{1,64}$")
    receipt: str = Field("", pattern="^[a-f0-9]{64}$")
    elapsed_ms: int | None = Field(None, ge=0, le=2592000000)
    source: Literal["platform", "external"] | None = None

    @model_validator(mode="after")
    def fields(self):
        required = {
            "shown": {"job", "receipt", "elapsed_ms"},
            "apply": {"job"},
            "interview": {"job"},
            "joined": {"source"},
        }.get(self.kind, set())
        if (
            self.model_fields_set != required | {"consent", "platform", "nonce", "kind"}
            or self.elapsed_ms is None
            and self.kind == "shown"
            or self.kind == "joined"
            and not self.source
        ):
            raise ValueError()
        return self


def record(store, e):
    if not e.consent or store.demo:
        return {"accepted": False}
    if e.job and e.job not in store.records:
        raise HTTPException(422, "无效岗位")
    if e.kind in ("shown", "apply"):
        j = store.records[e.job]
        with closing(sqlite3.connect(store.file)) as db:
            state = db.execute(
                "SELECT status,n FROM flags WHERE id=?", (e.job,)
            ).fetchone()
        if (
            not state
            or state[0] != "active"
            or state[1] >= 2
            or j.status != "active"
            or j.expires_at < pilot.today()
            or (e.kind == "shown" and not hmac.compare_digest(proof(e.job), e.receipt))
        ):
            raise HTTPException(422, "岗位无效或请刷新")
    with closing(sqlite3.connect(store.file)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS analytics_key(salt BLOB)")
        db.execute(
            "INSERT INTO analytics_key SELECT ? WHERE NOT EXISTS(SELECT 1 FROM analytics_key)",
            (secrets.token_bytes(32),),
        )
        salt = db.execute("SELECT salt FROM analytics_key").fetchone()[0]
        digest = lambda v: hmac.digest(salt, v.encode(), "sha256").hex()
        user = digest(e.platform + ":" + e.nonce)
        job = digest(e.job) if e.job else ""
        db.execute(
            """CREATE TABLE IF NOT EXISTS local_events(platform TEXT,anon TEXT,kind TEXT,job TEXT,day TEXT,ms INTEGER,source TEXT,PRIMARY KEY(platform,anon,kind,job))"""
        )
        rows = db.execute(
            "SELECT kind,job,day FROM local_events WHERE anon=?", (user,)
        ).fetchall()
        history = {(k, j): date.fromisoformat(d) for k, j, d in rows}
        day = pilot.today()
        if (e.kind, job) in history:
            return {"accepted": False}
        if e.kind != "plan":
            start = history.get(("plan", ""))
            if not start or not 0 <= (day - start).days < 30:
                raise HTTPException(409, "无有效观察窗")
            prev = {"apply": "shown", "interview": "apply"}.get(e.kind)
            if prev and (prev, job) not in history:
                raise HTTPException(409, "缺少前序事件")
            if e.source == "platform" and not any(k == "apply" for k, j in history):
                raise HTTPException(409, "缺少投递")
        db.execute(
            "INSERT INTO local_events VALUES (?,?,?,?,?,?,?)",
            (e.platform, user, e.kind, job, str(day), e.elapsed_ms, e.source),
        )
        return {"accepted": True}


def summary(file, start, platform, internal=False):
    if not internal:
        return {"status": "本地流量不对外披露"}
    with closing(sqlite3.connect("file:" + str(file) + "?mode=ro", uri=True)) as db:
        if not db.execute(
            "SELECT 1 FROM sqlite_master WHERE name='local_events'"
        ).fetchone():
            return {"status": "暂无数据"}
        rows = db.execute(
            """SELECT anon,kind,day,ms,source FROM local_events WHERE platform=? AND anon IN
        (SELECT anon FROM local_events WHERE kind='plan' AND day=? AND platform=?) ORDER BY rowid""",
            (platform, str(start), platform),
        )
        users = {}
        for u, k, d, t, s in rows:
            users.setdefault(u, {}).setdefault(
                k, ((date.fromisoformat(d) - start).days, t, s)
            )
    n = len(users)
    count = lambda k: sum(k in x for x in users.values())
    ratio = lambda a, b: round(a / b, 5) if b else "暂无数据"
    times = [x["shown"][1] for x in users.values() if "shown" in x]
    offers = [x["offer"][0] for x in users.values() if "offer" in x]
    coverage = lambda base: ratio(
        sum(
            bool(x.keys() & {"feedback", "offer", "joined", "interview"})
            for x in users.values()
            if base in x
        ),
        count(base),
    )
    return dict(
        local_only=True,
        mature=pilot.today() >= start + timedelta(days=30),
        platform=platform,
        cohort=str(start),
        plans=n,
        shown=len(times),
        applications=count("apply"),
        interviews=count("interview"),
        joined=count("joined"),
        first_ms=statistics.median(times) if times else "暂无数据",
        unmatched=ratio(n - len(times), n),
        apply_rate=ratio(count("apply"), len(times)),
        interview_rate=ratio(count("interview"), count("apply")),
        joined_rate=ratio(count("joined"), n),
        sources={
            src: ratio(
                sum(x.get("joined", (0, 0, None))[2] == src for x in users.values()),
                count("joined"),
            )
            for src in ("platform", "external")
        },
        offer_n=len(offers),
        offer_mean=statistics.mean(offers) if offers else "暂无数据",
        offer_median=statistics.median(offers) if offers else "暂无数据",
        feedback={k: coverage(k) for k in ("plan", "shown", "apply")},
    )


if __name__ == "__main__":
    for platform in ("web", "mini"):
        print(
            json.dumps(
                summary(sys.argv[1], date.fromisoformat(sys.argv[2]), platform, True),
                ensure_ascii=False,
            )
        )
