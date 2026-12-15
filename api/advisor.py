import asyncio, json, os, re, httpx

DEEPSEEK_URL = "https://api.deepseek.com/chat/completions"
MODELS = {"deepseek-flash", "deepseek-v4-pro", "deepseek-v4-flash"}
TIMEOUT = 12


def configuration():
    env = os.environ
    if env.get("DEEPSEEK_API_KEY"):
        model = env.get("DEEPSEEK_MODEL", "deepseek-flash")
        if (
            model in MODELS
            and env.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")
            == "https://api.deepseek.com"
        ):
            return DEEPSEEK_URL, model, "DEEPSEEK_API_KEY", True
        return None
    url, model = env.get("AI_URL", ""), env.get("AI_MODEL", "")
    if not (url and model and env.get("AI_KEY")):
        return None
    if "deepseek" in url.lower() or "deepseek" in model.lower():
        if (
            url in (DEEPSEEK_URL, "https://api.deepseek.com/v1/chat/completions")
            and model in MODELS
        ):
            return url, model, "AI_KEY", True
        return None
    if re.match(r"^https://|^http://(?:127\.0\.0\.1|localhost)(?::\d+)?/", url):
        return url, model, "AI_KEY", False


sections = ["项目经历", "工作经历", "技能清单"]
methods = [
    "按任务、行动和可核实结果重述已有经历",
    "说明自己承担的部分，区分团队成果",
    "用真实作品说明工具如何用于具体任务",
]
gaps = [
    "缺少证据的技能先做练习，标注练习性质",
    "向招聘方确认未注明的条件",
    "先补基础课程，再整理可展示的作品",
]


def unique(pairs):
    d = dict(pairs)
    if len(d) != len(pairs):
        raise ValueError()
    return d


async def advise(store, device, labels, jobs):
    url, model, key, deepseek = configuration()
    # Opaque per-request references keep source identifiers inside the backend.
    ids = [f"c{i}" if deepseek else j["job_id"] for i, j in enumerate(jobs)]
    refs = dict(zip(ids, jobs))
    options = dict(section=sections, method=methods, gap=gaps)
    props = {k: dict(type="string", enum=v) for k, v in options.items()}
    props["order"] = dict(
        type="array",
        items=dict(type="string", enum=ids) if ids else dict(type="string"),
        maxItems=len(ids),
    )
    schema = dict(
        type="object",
        properties=props,
        required=list(props),
        additionalProperties=False,
    )
    payload = dict(
        model=model,
        messages=[
            dict(
                role="system",
                content="根据技能与岗位标签，选择最适合的真实经历改写与补齐方式。按匹配度排列全部候选编号，无候选返回空数组。仅输出指定 JSON，禁止虚构、承诺、链接。",
            ),
            dict(
                role="user",
                content=json.dumps(
                    dict(
                        labels,
                        candidates=[
                            dict(
                                job_id=ref,
                                level=j["level"],
                                missing=len(j["missing"]),
                            )
                            for ref, j in refs.items()
                        ],
                    ),
                    ensure_ascii=False,
                ),
            ),
        ],
        response_format=dict(
            type="json_schema",
            json_schema=dict(name="advice", strict=True, schema=schema),
        ),
    )
    if deepseek:
        example = {k: v[0] for k, v in options.items()} | {"order": ids}
        payload.update(
            response_format={"type": "json_object"},
            thinking={"type": "disabled"},
            max_tokens=1024,
        )
        payload["messages"][0]["content"] += (
            "仅输出一个 json 对象。每个编号恰好一次。按输入选择，不照抄示例。示例"
            + json.dumps(example, ensure_ascii=False)
            + "。必须符合以下 JSON Schema "
            + json.dumps(schema, ensure_ascii=False)
        )
    async with (
        asyncio.timeout(TIMEOUT),
        httpx.AsyncClient(trust_env=False, timeout=TIMEOUT) as client,
    ):
        for attempt in range(2):
            if not store.permit(device):
                return None
            r = await client.post(
                url,
                headers={"Authorization": "Bearer " + os.environ[key]},
                json=payload,
            )
            r.raise_for_status()
            try:
                choice = r.json()["choices"][0]
                if deepseek and choice["finish_reason"] != "stop":
                    raise ValueError()
                a = json.loads(
                    choice["message"]["content"],
                    object_pairs_hook=unique,
                )
                if re.search(
                    "保证就业|100%录取|稳拿offer|包入职|零风险高薪|必须先交费",
                    json.dumps(a, ensure_ascii=False),
                    re.I,
                ):
                    raise ValueError()
                if (
                    not isinstance(a, dict)
                    or a.keys() != props.keys()
                    or any(a[k] not in v for k, v in options.items())
                    or type(a["order"]) != list
                    or sorted(a["order"]) != sorted(ids)
                ):
                    raise ValueError()
                jobs[:] = [refs[k] for k in a["order"]]
                return f"{a['section']} · {a['method']}。{a['gap']}。"
            except (ValueError, TypeError, KeyError, IndexError):
                if attempt:
                    raise
