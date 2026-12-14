"""Refresh the local evidence file only after all allowlisted pages pass."""

from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
import json, re, subprocess
from tempfile import TemporaryDirectory

channels = [
    ("BOSS直聘", "https://www.zhipin.com/"),
    ("猎聘", "https://www.liepin.com/"),
    ("前程无忧", "https://www.51job.com/"),
]
record = Path(__file__).with_name("channels.json")


def verify():
    rows = []
    with TemporaryDirectory() as temp:
        html = Path(temp) / "page"
        for name, url in channels:
            status = subprocess.check_output(
                [
                    "curl",
                    "-fsS",
                    "--max-time",
                    "15",
                    "-o",
                    str(html),
                    "-w",
                    "%{http_code}",
                    url,
                ],
                text=True,
            )
            title = re.search("<title>([^<]*)", html.read_text(errors="replace"), re.I)
            if status != "200" or not title or name not in title[1]:
                raise ValueError(f"{name} 首页未通过核验，请检查响应")
            rows.append(
                dict(
                    name=name,
                    url=url,
                    status=int(status),
                    title=title[1],
                    verified_at=datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(
                        timespec="seconds"
                    ),
                )
            )
    record.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    verify()
