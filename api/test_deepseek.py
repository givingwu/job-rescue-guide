import unittest
import asyncio
import json
import os
from unittest.mock import patch, Mock
from . import advisor, test_pilot


@patch.dict(os.environ, DEEPSEEK_API_KEY="mock", clear=True)
class DeepSeek(unittest.TestCase):
    setUp = test_pilot.Pilot.setUp

    def test_config(self):
        self.assertEqual(
            advisor.configuration()[:2], (advisor.DEEPSEEK_URL, "deepseek-flash")
        )
        with patch.dict(os.environ, DEEPSEEK_MODEL="unknown"):
            self.assertIsNone(advisor.configuration())
        with patch.dict(os.environ, DEEPSEEK_BASE_URL="https://example.invalid"):
            self.assertIsNone(advisor.configuration())
        with patch.dict(
            os.environ,
            clear=True,
            AI_URL=advisor.DEEPSEEK_URL,
            AI_MODEL="deepseek-v4-pro",
            AI_KEY="mock",
        ):
            self.assertTrue(advisor.configuration()[3])
            os.environ["AI_URL"] = "https://example.invalid"
            self.assertIsNone(advisor.configuration())

    @patch.object(test_pilot.main, "ai", True)
    @patch.object(advisor.httpx.AsyncClient, "post")
    def test_retry(self, post):
        good = json.dumps(
            dict(
                section=advisor.sections[1],
                method=advisor.methods[0],
                gap=advisor.gaps[1],
                order=["c0"],
            )
        )

        def answer(content, reason="stop"):
            return Mock(
                **{
                    "json.return_value": {
                        "choices": [
                            {"message": {"content": content}, "finish_reason": reason}
                        ]
                    }
                }
            )

        p = dict(
            jd="Excel，地址松江路18号，微信abc888",
            city="上海",
            role="测试",
            device="anonymous1",
        )
        self.client.post("/guide", json=p)
        post.assert_not_called()
        for bad in [
            answer("   "),
            answer(good, "length"),
            answer('{"order":[],' + good[1:]),
        ]:
            post.side_effect = [bad, answer(good)]
            r = self.client.post("/guide", json=p | dict(consent=True)).json()
            self.assertTrue(r["mode"].startswith("AI "))
            self.assertEqual(post.call_count, 2)
            post.reset_mock()
        self.assertEqual(r["jobs"][0]["job_id"], "demo-0")

    @patch.object(test_pilot.main, "ai", True)
    def test_deadline(self):
        self.assertEqual(advisor.TIMEOUT, 12)

        async def stall(*args, **kwargs):
            await asyncio.sleep(13)
            raise AssertionError()

        with (
            patch.object(advisor, "TIMEOUT", 0.1),
            patch.object(advisor.httpx.AsyncClient, "post", stall),
        ):
            r = self.client.post("/guide", json=dict(jd="Excel", consent=True)).json()
            self.assertIn("暂不可用", r["mode"])
