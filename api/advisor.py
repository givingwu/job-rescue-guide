import asyncio, json, os, re, httpx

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
    ids = [j["job_id"] for j in jobs]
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
        model=os.environ["AI_MODEL"],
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
                                job_id=j["job_id"],
                                level=j["level"],
                                missing=len(j["missing"]),
                            )
                            for j in jobs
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
    url = os.environ["AI_URL"]
    if not re.match(r"^https://|^http://(?:127\.0\.0\.1|localhost)(?::\d+)?/", url):
        raise ValueError()
    async with (
        asyncio.timeout(12),
        httpx.AsyncClient(trust_env=False, timeout=12) as client,
    ):
        for attempt in range(2):
            if not store.permit(device):
                return None
            r = await client.post(
                url,
                headers={"Authorization": "Bearer " + os.environ["AI_KEY"]},
                json=payload,
            )
            r.raise_for_status()
            try:
                a = json.loads(
                    r.json()["choices"][0]["message"]["content"],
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
                jobs.sort(key=lambda j: a["order"].index(j["job_id"]))
                return f"{a['section']} · {a['method']}。{a['gap']}。"
            except (ValueError, TypeError, KeyError, IndexError):
                if attempt:
                    raise
