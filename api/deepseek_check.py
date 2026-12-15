"""Explicit live synthetic check. No raw prompts, headers or remote bodies logged."""

import os
import sys
import time
from collections import Counter
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient
from . import advisor


def run(directory):
    cfg = advisor.configuration()
    if not cfg or not cfg[3]:
        print("SKIP DeepSeek configuration unavailable or invalid. Live requests=0")
        return 2
    # Set before importing main so production records are never opened.
    os.environ.pop("JOB_MANIFEST", None)
    os.environ["JOB_DB"] = directory + "/empty.sqlite"
    from . import main, demo, pilot
    from .test_matrix import cases

    main.store = pilot.Store(directory + "/synthetic.sqlite", demo.samples(), True)
    client = TestClient(main.app, raise_server_exceptions=False)
    original = httpx.AsyncClient.post
    totals = Counter()

    for n, case in enumerate([dict(city="上海", role="测试", skill="Excel")] + cases):
        device = f"synthetic{n:02}"
        if n == 50:
            for _ in range(10):
                main.store.permit(device)
        attempts = 0

        async def send(self, url, **kwargs):
            nonlocal attempts
            attempts += 1
            if n == 48:
                raise TimeoutError()
            if n == 49:
                return httpx.Response(
                    200,
                    request=httpx.Request("POST", url),
                    json={
                        "choices": [
                            {"finish_reason": "stop", "message": {"content": "invalid"}}
                        ]
                    },
                )
            return await original(self, url, **kwargs)

        start = time.monotonic()
        with patch.object(httpx.AsyncClient, "post", send):
            response = client.post(
                "/guide", json=dict(consent=True, device=device, jd="Excel") | case
            )
        elapsed = round(1000 * (time.monotonic() - start))
        result = response.json() if response.status_code == 200 else {}
        risk = 25 <= n <= 30
        expected = (
            "risk"
            if risk
            else {
                44: "fraud",
                47: "declined",
                48: "timeout",
                49: "invalid",
                50: "quota",
            }.get(n, "live")
        )
        ai = result.get("mode", "").startswith("AI ")
        ok = (
            len(result.get("paths", [])) == 3
            and bool(result.get("risk")) == risk
            and (not risk or not result["jobs"])
            and ai == (expected == "live")
            and (
                attempts in (1, 2)
                if expected == "live"
                else attempts == {48: 1, 49: 2}.get(n, 0)
            )
        )
        status = expected if ok else "failed"
        if not ai:
            totals["rule_mode"] += int(n > 0 and "规则模式" in result.get("mode", ""))
        print(
            f"S{n:02} expected={expected} status={status} attempts={attempts} ms={elapsed} ai={ai}",
            flush=True,
        )
        if n == 0 and not ok:
            print("STOP smoke failed. Matrix skipped.")
            return 1
        if n:
            totals[status] += 1
    print(dict(totals))
    return int(bool(totals["failed"]))


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        sys.exit(run(directory))
