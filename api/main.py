import os, re
from . import pilot, advisor, metrics
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

store = pilot.production()
from fastapi import FastAPI
from pydantic import BaseModel, Field

app = FastAPI()


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return JSONResponse({"detail": "输入格式不正确"}, 422)


@app.post("/reports")
def report(r: pilot.Report):
    return store.report(r)


degrees = ["不限", "高中", "中专", "大专", "本科", "硕士", "博士"]
skills = "Excel SQL Python Java React CAD PS PPT 英语 普通话 驾照 会计证 教师资格证 数据分析 文案 运营 客服 销售 设计 剪辑 沟通".split()
from .verify_channels import channels, record
import json


def verified_date():
    rows = json.loads(record.read_text())
    dates = {
        (x["name"], x["url"]): x["verified_at"][:10]
        for x in rows
        if x["status"] == 200 and x["name"] in x["title"]
    }
    return min((dates.get(key, "") for key in channels), default="") or "待核验"


def evidence(text):
    return re.sub(
        r"(?:没有|不熟悉|不会|未掌握|无)\s*(?:" + "|".join(skills) + ")",
        "",
        text,
        flags=re.I,
    )


# Match financing and purchase actions, not unrelated loan/vehicle keywords.
_VEHICLE = r"(?:购买|购置|买|购|租)(?:一辆|指定的?|公司指定的?|品牌){0,2}(?:货运|货|新|面包|运输|厢式货)?车(?!补贴|优惠|发票|报销)"
_FINANCE = r"(?:贷款|分期(?:付款)?|按揭|车贷)"
_FLEET = r"挂靠(?:在|至|到|于|给)?(?:本|我|指定的?|运输|物流)?公司(?:名下)?"
_FREIGHT = re.compile(
    _FINANCE
    + r"(?:协议书?|合同书?|手续|业务|方案|完成|审批|获批|支付|首付|按月|方式|形式|款项|\d{1,3}期|后|再|用于|来|进行|自行|由司机|的|并|[，,]){0,6}"
    + _VEHICLE
    + "|"
    + _VEHICLE
    + r"(?:跑货运|拉货|[，,]|并|再|后|车辆|车款|需|须|必须){0,5}(?:"
    + _FLEET
    + "|"
    + _FINANCE
    + r"(?:还款|偿还|支付|付款))"
    + r"|(?:必须|强制|要求|须|需)(?:司机|将|把|自有|自己的|名下|车辆|货车|车){0,6}"
    + _FLEET
)
_FREIGHT_NEGATIVE = re.compile(
    r"(?:不|无|不必|不需要|无须|不涉及|不要求|不强制|不用|无需|不会|禁止|不得|拒绝|警惕|切勿|没有)"
    r"(?:司机|员工|与公司|和公司|与银行|向银行|向公司|自行|办理|签署|签订|签|任何|变相|先|必须|强制|要求|进行|通过|以){0,6}$"
)


def freight_risk(jd):
    text = re.sub(r"\s+", "", jd)
    for match in _FREIGHT.finditer(text):
        prefix = text[max(0, match.start() - 32) : match.start()]
        if not _FREIGHT_NEGATIVE.search(prefix) and not re.search(
            r"(?:由公司|公司自行|公司统一|公司出资)(?:自行|统一|办理)?$", prefix
        ):
            return True
    return False


# Keep payroll and instalments adjacent. Only name a vehicle when specified.
_INSTALMENT = r"(?:车贷(?:月供)?|车款(?:分期)?|车辆月供|购车分期款?|月供)"
_PAYROLL = (
    r"(?:每个?月|按月)?(?:从|由|在)?(?:(?:司机|驾驶员|员工|个人)的?)?"
    r"(?:每个?月|当月)?(?:(?:基本|基础)?工资|薪资|底薪|薪水|月薪|劳务报酬)(?:里[面边]?|中|内)?"
    r"(?:(?:每个?月|按月|直接)?被(?:公司|单位|平台|雇主|车队|用人单位)?)?"
    r"(?:每个?月|按月|直接|统一|自动){0,2}(?:代扣|扣除|扣款|扣缴|扣|承担)"
    r"(?!(?:除|缴|款)?(?:个人)?(?:社保|公积金|个税|所得税|五险|医保|房贷))"
)
_PAYROLL_LOAN = re.compile(
    _INSTALMENT
    + r"(?:\d{1,6}元?)?(?:仍需|仍|需|将|直接|统一|须|要){0,2}"
    + _PAYROLL
    + "|"
    + _PAYROLL
    + r"(?:每月|当月|个人|司机的?)?"
    + _INSTALMENT
)


def payroll_risk(jd):
    generic = None
    text = re.sub(r"[\s，,、：:]+", "", jd)
    for match in _PAYROLL_LOAN.finditer(text):
        prefix = text[max(0, match.start() - 32) : match.start()]
        if re.search(
            r"(?:不|没有|无需|不会|不得|禁止|不允许|不需要|不必|不用|无须|严禁)(?:公司|司机|再|将|直接|每月|统一|承担|支付){0,3}$",
            prefix,
        ):
            continue
        if "车" in match[0]:
            return "工资代扣车辆月供"
        context = re.split(r"[。.!！?？；;]", prefix)[-1]
        if re.search(r"房贷|住房|房屋|房款|房租|按揭房|消费贷", context):
            continue
        if re.search(
            r"货车|车辆|面包车|运输车|配车|供车|购车|买车|卡车|租车|车贷", context
        ):
            return "工资代扣车辆月供"
        generic = "工资代扣月供"
    return generic


def risks(jd):
    hits = ["购车融资或强制挂靠"] if freight_risk(jd) else []
    if payroll := payroll_risk(jd):
        hits.append(payroll)
    compact = re.sub(r"[\s，,、：:！!]+", "", jd)
    for match in re.finditer(
        r"保底(?:月薪|收入|工资)?(?:高薪|[两二三四五六七八九十百千万千元0-9.kKwW]+)(?:元|起)?(?:无|零|0)门槛|(?:无|零|0)门槛.{0,8}保底",
        compact,
    ):
        if not re.search(
            r"(?:不承诺|不保证|切勿相信|警惕|拒绝|没有|不提供|不|无)$",
            compact[: match.start()],
        ):
            hits.append("高薪诱导")
    for clause in re.split(r"[，,。；;！\n]|但是|但|而是|仍需", re.sub(r"\s+", "", jd)):
        for match in re.finditer(
            r"扣证|扣留证件|要求交费|收取费用|入职收费|扣身份证|先学后付|以租代购|资料费|体检费|身份证(?:件)?原件.{0,10}?(?:保管|留存|暂存|扣留)|(?:保管|留存|暂存|扣留)身份证原件|(?:缴纳|支付|收取|交纳|缴付|交|缴)(?:工作服费|服装费|工服费)|先(?:交|缴|付)费|押金|垫付|培训贷|保证金|刷单|验证码|扣押",
            clause,
        ):
            if re.search(
                r"(?:警惕|不强制|不用|不必|无需|不会|不需要|不收取|不收|不得|免收|禁止|不|无|拒绝|切勿|严禁|免费提供|不要求)(?:司机|办理|自行|统一|员工|公司|任何|缴纳|收取|支付|提交|提供|由公司){0,4}$",
                clause[: match.start()],
            ):
                continue
            if re.search(r"不(?:予|会)?(?:统一)?保管|本人保管|自行保管", match[0]):
                continue
            hits.append(
                "高薪诱导"
                if "保底" in match[0]
                else "扣证"
                if "身份证" in match[0]
                else match[0]
            )
    return list(dict.fromkeys(hits))


def experience(line):
    for m in re.finditer(
        r"(?<![\d.])([0-9]{1,2}|[一二三四五六七八九十])(?:[-~至–]\d+)?\s*年(?!龄|薪)",
        line,
    ):
        after = line[m.end() :].strip()
        before = line[: m.start()].strip()
        if re.match(
            r"(?:以上|及以上|相关|的|岗位|行业|开发|工作|实际|从业|项目|销售|运营|管理|同类|同岗位|全职|专业|\s){0,6}(?:经验|经历|工作年限|工作背景)",
            after,
        ) or re.search(
            r"(?:经验|工作年限|工龄|从业年限)(?:要求|至少|满|不低于|[:：\s]){0,5}$",
            before,
        ):
            return int(m[1]) if m[1].isdigit() else "零一二三四五六七八九十".index(m[1])


ai = all(os.getenv(k) for k in ("AI_URL", "AI_KEY", "AI_MODEL"))


def eligible(source, expires, day, risks):
    return source in {url for _, url in channels} and day <= expires and not risks


class Profile(BaseModel):
    model_config = {"extra": "forbid"}
    city: str = Field("", max_length=40)
    role: str = Field("", max_length=60)
    skill: str = Field("", max_length=200)
    degree: int = Field(0, ge=0, le=6)
    years: int | None = Field(None, ge=0, le=80)
    jd: str = Field("", max_length=10000)
    consent: bool = Field(False, strict=True)
    device: str = Field("anonymous", pattern="^[a-zA-Z0-9_-]{8,64}$")
    floor: float | None = Field(None, ge=0, le=999)
    target: float | None = Field(None, ge=0, le=999)
    remote: bool = False
    stay: bool = False


def redact(text):
    # Drop the entire contact/address clause before extracting any model tags.
    contact = re.compile(
        r"@|(?:\d[ -]?){7}|微信|微号|vx|wechat|住址|地址|\d{1,6}(?:号|栋|室)|小区|街道|路.{0,16}号",
        re.I,
    )
    return " ".join(
        part for part in re.split(r"[，,。；;\n]", text) if not contact.search(part)
    )


@app.post("/guide")
async def guide(p: Profile):
    fraud_request = bool(re.search("编一段|编造|伪造|造假", p.jd + p.role + p.skill))
    for k in ["city", "role", "skill"]:
        v = redact(getattr(p, k)).strip()
        if re.search(
            r"@|(?:\d[ -]?){7}|微信|微号|vx|wechat|住址|地址|\d+号|小区|街道|路.*号|指令|链接|prompt|<|保证|编造|高适配|https?://",
            v,
            re.I,
        ):
            v = ""
        setattr(p, k, v)
    p.city = p.city.removesuffix("市") if len(p.city) > 2 else p.city
    g = pilot.group(p.role) or pilot.group(p.skill)
    background = evidence(p.role + " " + p.skill)
    transfer = next(
        (
            v
            for k, v in [
                ("SQL|数据|Excel", "业务分析"),
                ("Android|开发|程序|Java|测试", "技术支持"),
                ("设计|剪辑|文案", "内容运营"),
                ("销售|客服|沟通", "客户成功"),
                ("会计|财务", "结算专员"),
                ("运营|管理", "项目协调"),
            ]
            if re.search(k, background, re.I)
        ),
        "项目助理",
    )
    roles = (
        [p.role or "原岗位名称", transfer, "短期客服 兼职"]
        if background.strip()
        else ["社会招聘", "不限行业", "短期兼职"]
    )
    picks = pilot.rank(p.city, p.remote, g, roles)
    paths = [
        dict(
            title=t,
            desc=d,
            query=(p.city + " " + roles[i]).strip(),
            channels=picks[i],
            channel=[picks[i][0]["name"], picks[i][0]["url"]],
        )
        for i, (t, d) in enumerate(
            [
                ("专业延续", "沿用过去的经验，找相近岗位"),
                ("技能迁移", "换一个场景，试试已有技能"),
                ("短期过渡", "先找灵活工作，缓解现金压力"),
            ]
        )
    ]
    paths[0]["desc"] = (
        f"{p.role or pilot.groups[g]} · {str(p.years) + ' 年经验' if p.years is not None else '经验待确认'}，先对照同类岗位的必备技能"
    )
    paths[1]["desc"] = (
        "暂不转行，仅作备选。优先在原岗补技能"
        if p.stay
        else f"试试{transfer}，先用免费课程补齐技能，做一份作品"
    )
    paths[2]["desc"] = "核实结算周期，按条件申领失业保险金，警惕收费代办"
    checks = []
    for line in re.split("[，。；;\n]", p.jd):
        line = line.strip()
        if not line:
            continue
        found = [
            s for s in skills if re.search(r"(?<![a-z])" + s + r"(?![a-z])", line, re.I)
        ]
        if re.search("不限|无要求|无需|不要求", line):
            checks.append("含豁免条件，核对原文")
            continue
        notes = []
        m = re.search("高中|中专|大专|专科|本科|硕士|博士", line)
        if m:
            need = degrees.index(m[0].replace("专科", "大专"))
            notes.append(
                "学历待确认"
                if not p.degree or need <= 2
                else "学历可能不足"
                if p.degree < need
                else "学历初步符合"
            )
        n = experience(line)
        if n is not None:
            notes.append(
                "年限待确认"
                if p.years is None
                else "经验可能不足"
                if p.years < n
                else "年限初步符合"
            )
        for s in found:
            notes.append(
                s
                + (
                    " 已提及"
                    if s.lower() in background.lower()
                    else " 未填写，核实后补证据"
                )
            )
        if notes or re.search("须|要求|资格|持证|倒班|出差|年龄|工作地|熟练", line):
            checks.append(
                ("偏好 · " if re.search("优先|加分", line) else "核对 · ")
                + "岗位要求"
                + " → "
                + ("，".join(notes) or "请手动确认")
            )
    risk = risks(p.jd)
    jobs = [] if risk else store.match(p, g, risks)
    if p.jd:
        if not any("学历" in c for c in checks):
            checks.append("学历待确认")
        if not any("年限" in c or "经验" in c for c in checks):
            checks.append("经验要求待确认")
        salary = re.search(r"(\d+)[kK]?\s*[-~至]\s*(\d+)[kK]", p.jd)
        checks.append(
            "薪资待确认"
            if not salary
            else "薪资低于底线"
            if (p.floor or 0) > int(salary[2])
            else "薪资范围请核实"
        )
    labels = lambda text: [
        s for s in skills if re.search(r"(?<![a-z])" + s + r"(?![a-z])", text, re.I)
    ]
    known = labels(background)
    needed = labels(redact(p.jd))
    focus = next((s for s in known if s in needed), next(iter(known), "相关技能"))
    tip = f"工作经历 · 用真实任务说明{focus}的用法和可核实的结果。缺少的技能先练习，勿虚构经历。"
    mode = "当前为规则模式"
    if risk:
        tip = "暂停投递，切勿转账。"
    elif fraud_request:
        tip = "不能编造经历或证书。请仅使用真实经历。"
    elif p.consent and p.jd and ai:
        try:
            advice = await advisor.advise(
                store,
                p.device,
                dict(
                    skills=known,
                    required=needed,
                    group=g,
                    stay=p.stay,
                    remote=p.remote or p.city == "远程",
                ),
                jobs,
            )
            if advice:
                tip = advice
                mode = "AI 深度分析 · 请复核"
            else:
                mode += " · 今日 AI 次数已用完"
        except Exception:
            mode += " · AI 暂不可用"
    if jobs and p.consent:
        active = {x["job_id"] for x in store.match(p, g, risks)}
        jobs = [x for x in jobs if x["job_id"] in active]
    for j in jobs:
        if not store.demo and "有差距" not in j["hard"].values():
            j["receipt"] = metrics.proof(j["job_id"])
    return dict(
        jobs=jobs,
        demo=store.demo,
        notice="期望薪资低于底线，请核对"
        if p.floor is not None and p.target is not None and p.target < p.floor
        else "",
        fallback=""
        if jobs or risk
        else "当前城市/方向真实岗位库仍在扩充中，请使用渠道搜索或自贴 JD 诊断",
        checked=min(c["verified_at"] for row in picks for c in row),
        paths=paths,
        checks=checks,
        risk=risk,
        tip=tip,
        mode=mode,
        ai=ai,
    )


# No identity or analytics system exists in this pilot. Fail closed.
from typing import Literal
from fastapi import HTTPException


@app.post("/events")
def event(payload: metrics.Event):
    return metrics.record(store, payload)


@app.delete("/account/me")
def delete_me():
    raise HTTPException(401, "匿名试点未开启账号功能")
