"""Synthetic local rehearsal only. Never imported by main."""

from tempfile import TemporaryDirectory
from datetime import timedelta
from . import pilot


def samples():
    for i in range(16):
        group = list(pilot.groups)[i % 3]
        d = pilot.today() - timedelta(days=15 if i in (12, 13) else 0)
        yield dict(
            job_id=f"demo-{i}",
            title=["前端开发", "电商运营", "客服"][i % 3]
            + {14: "收押金", 15: "培训贷"}.get(i, ""),
            company="演练企业",
            city=["上海", "深圳", "杭州", "远程"][i % 12 // 3],
            role_group=group,
            applicable_path_tags=pilot.paths,
            salary_min_k=10,
            salary_max_k=18,
            min_years=2,
            education_req="大专",
            required_skills=["Excel"],
            nice_to_have_skills=[],
            source_channel_id="zhipin",
            source_url=f"https://www.zhipin.com/demo/{i}",
            published_at=d,
            verified_at=d,
            expires_at=d + timedelta(days=14),
            status="active",
            report_count=0,
        )


def create():
    from . import main

    main.app.state.tmp = TemporaryDirectory()
    main.store = pilot.Store(main.app.state.tmp.name + "/test.db", samples(), True)
    main.ai = False
    return main.app
