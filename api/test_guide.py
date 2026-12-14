import unittest
from datetime import date
from unittest.mock import patch
from fastapi.testclient import TestClient
from api import main

client = TestClient(main.app)
day = date(2026, 12, 14)
source = "https://www.zhipin.com/"
# Synthetic fixtures never imported by the application.
fixtures = [
    ("正常", "大专及以上，2年经验，Excel", source, date(2027, 1, 1), True),
    ("过期", "大专及以上", source, date(2026, 12, 13), False),
    ("风险", "入职收取押金", source, day, False),
    ("伪造来源", "Excel", "https://www.zhipin.com.evil.test/", day, False),
]


class Cases(unittest.TestCase):
    def guide(self, **p):
        r = client.post("/guide", json=p)
        self.assertEqual(r.status_code, 200)
        return r.json()

    def test_sources(self):
        for name, jd, url, end, ok in fixtures:
            result = self.guide(degree=3, years=2, skill="Excel", jd=jd)
            self.assertEqual(main.eligible(url, end, day, result["risk"]), ok, name)
            if name == "正常":
                self.assertIn("初步符合", str(result["checks"]))
            self.assertTrue(
                all(
                    x["channel"][1] in [c["url"] for c in main.pilot.seed]
                    for x in result["paths"]
                )
            )

    def test_gap(self):
        result = self.guide(jd="本科，3年经验，SQL", degree=3, years=1)
        for key in ["学历可能不足", "经验可能不足", "未填写"]:
            self.assertIn(key, str(result["checks"]))

    def test_city(self):
        self.assertEqual(self.guide(city="杭州")["paths"][0]["query"], "杭州 社会招聘")

    @patch.dict(
        "os.environ", AI_URL="https://example.invalid", AI_MODEL="test", AI_KEY="test"
    )
    @patch.object(main, "ai", True)
    @patch.object(main.advisor.httpx.AsyncClient, "post", side_effect=TimeoutError)
    def test_fallback(self, post):
        self.guide(jd="Excel")
        post.assert_not_called()
        result = self.guide(jd="Excel 联系人张三", city="杭州", consent=True)
        self.assertIn("规则模式", result["mode"])
        self.assertNotIn("张三", str(post.call_args))
        self.assertNotIn("杭州", str(post.call_args))

    def test_closed(self):
        self.assertEqual(client.delete("/account/me").status_code, 401)
        self.assertEqual(client.delete("/account/123").status_code, 404)
        self.assertEqual(client.post("/guide", json={"userId": 1}).status_code, 422)
        self.assertEqual(
            client.post("/events", json={"slot": 1, "name": "x"}).status_code, 422
        )
        for i in range(1, 6):
            self.assertEqual(client.post("/events", json={"slot": i}).status_code, 422)

    def test_verified_evidence(self):
        self.assertEqual(len(main.pilot.seed),20)
        for c in main.pilot.seed:
            self.assertEqual(main.pilot.checked(c),c["verified_at"])
            self.assertEqual(main.pilot.checked(dict(c,verification_evidence="")),"待核验")
        with patch.dict(main.pilot.sources["si_12333"],verified_at="2025-01-02"):
            self.assertEqual(self.guide()["checked"],"2025-01-02")

    @patch.object(main, "ai", True)
    @patch.object(main.advisor.httpx.AsyncClient, "post")
    def test_risk(self, post):
        for text in [
            "入职需提交身份证原件由公司统一保管",
            "入职需自行缴纳服装费500元",
            "需先交费300元",
            "不收押金，但需先交费300元",
        ]:
            self.assertTrue(self.guide(jd=text, consent=True)["risk"], text)
        post.assert_not_called()
        for text in [
            "入职核验身份证原件，当场归还",
            "身份证原件由本人保管",
            "无需自行缴纳服装费",
            "不收取押金",
            "无需先交费",
            "免费提供工作服",
            "不会扣押身份证原件",
        ]:
            self.assertFalse(self.guide(jd=text)["risk"], text)

    def test_experience(self):
        for text in [
            "合同期一年，表现良好可续签",
            "合同期限3年，年薪20万",
            "工作年限不限，合同期一年",
        ]:
            self.assertNotIn(
                "年限初步符合", str(self.guide(jd=text, years=2)["checks"])
            )
            self.assertNotIn(
                "经验可能不足", str(self.guide(jd=text, years=0)["checks"])
            )
        for text in [
            "合同期一年，表现良好可续签，需3年工作经验",
            "合同期一年且需三年以上相关经验",
            "经验要求：3-5年，合同期一年",
        ]:
            self.assertIn(
                "经验可能不足", str(self.guide(jd=text, years=2)["checks"]), text
            )
