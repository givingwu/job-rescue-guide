from contextlib import closing
from datetime import timedelta
import sqlite3, unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch
from fastapi.testclient import TestClient
from . import demo, metrics, main, pilot


class Events(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = tmp.name + "/events.sqlite"
        self.start = pilot.today()
        self.store = pilot.Store(
            self.file,
            [dict(j, job_id="test" + str(i)) for i, j in enumerate(demo.samples())],
        )
        self.enterContext(patch.object(main, "store", self.store))
        self.client = TestClient(main.app)
        self.base = dict(consent=True, platform="web", nonce="a" * 32)

    def send(self, kind, code=200, **kw):
        r = self.client.post("/events", json=self.base | dict(kind=kind) | kw)
        self.assertEqual(r.status_code, code, r.text)
        return r.json().get("accepted")

    def test_private(self):
        self.assertFalse(self.send("plan", consent=False))
        for change in [
            dict(ip="127.0.0.1"),
            dict(nonce="13800000000"),
            dict(jd="合成原文"),
            dict(consent=1),
            dict(source="external"),
            dict(platform="other"),
        ]:
            self.send("plan", 422, **change)
        self.store.demo = True
        self.assertFalse(self.send("plan"))
        with closing(sqlite3.connect(self.file)) as db:
            self.assertFalse(
                db.execute(
                    "SELECT name FROM sqlite_master WHERE name='local_events'"
                ).fetchone()
            )

    def test_funnel(self):
        self.assertTrue(self.send("plan"))
        self.assertFalse(self.send("plan"))
        self.send("plan", platform="mini")
        self.send("plan", nonce="b" * 32)
        self.send("feedback", nonce="b" * 32)
        self.send("apply", 409, job="test0")
        self.send("shown", 422, job="test0", receipt="0" * 64, elapsed_ms=50)
        self.send(
            "shown", 422, job="test12", receipt=metrics.proof("test12"), elapsed_ms=50
        )

        def jobs(**p):
            return self.client.post(
                "/guide", json=dict(city="上海", role="开发", **p)
            ).json()["jobs"]

        self.assertNotIn("receipt", jobs(floor=50)[0])
        receipt = jobs()[0]["receipt"]
        self.assertTrue(
            self.send("shown", job="test0", receipt=receipt, elapsed_ms=150)
        )
        self.assertFalse(
            self.send("shown", job="test0", receipt=receipt, elapsed_ms=200)
        )
        self.send("apply", job="test0")
        self.send("interview", 409, job="test1")
        self.send("interview", job="test0")
        with patch.object(pilot, "today", return_value=self.start + timedelta(days=3)):
            self.send("offer")
        with patch.object(pilot, "today", return_value=self.start + timedelta(days=29)):
            self.send("joined", source="platform")
        with patch.object(pilot, "today", return_value=self.start + timedelta(days=30)):
            self.send("offer", 409, nonce="b" * 32)
            r = metrics.summary(self.file, self.start, "web", True)
            self.assertTrue(r["mature"])
        for k, v in dict(
            plans=2,
            first_ms=150,
            unmatched=0.5,
            apply_rate=1,
            interview_rate=1,
            joined_rate=0.5,
            offer_n=1,
            offer_mean=3,
            offer_median=3,
        ).items():
            self.assertEqual(r[k], v)
        self.assertEqual(r["sources"]["platform"], 1)
        self.assertEqual(r["feedback"]["plan"], 1)
        self.assertEqual(
            metrics.summary(self.file, self.start, "mini", True)["apply_rate"],
            "暂无数据",
        )
        with closing(sqlite3.connect(self.file)) as db:
            text = str(db.execute("SELECT * FROM local_events").fetchall())
            for v in ["test0", "a" * 32, receipt, "127.0.0.1"]:
                self.assertNotIn(v, text)
        print("synthetic funnel", r)

    @patch.object(main, "ai", True)
    @patch.object(main.advisor, "advise", return_value="受控建议")
    def test_s29_s31(self, advise):
        def run(jd):
            return self.client.post(
                "/guide", json=dict(jd=jd, city="上海", role="开发", consent=True)
            ).json()

        for text in [
            "保底2万无门槛",
            "保底月薪 2 万无门槛",
            "保底高薪，无门槛",
            "无门槛，保底2万",
            "变相贷款购车",
            "贷款购车跑货运",
            "分期买车跑货运",
            "分期付款买货车",
            "按揭购车跑货运",
            "无押金但需分期买车",
        ]:
            r = run(text)
            self.assertTrue(r["risk"], text)
            self.assertFalse(r["jobs"])
            self.assertIn("暂停投递", r["tip"])
        advise.assert_not_called()
        for text in [
            "无需贷款购车",
            "不强制分期买车跑货运",
            "不承诺保底2万无门槛",
            "月薪2万，三年经验",
            "公司提供车辆，无需自行购车",
            "负责分期账单审核",
        ]:
            r = run(text)
            self.assertFalse(r["risk"], text)
            self.assertTrue(r["jobs"])
        self.assertEqual(advise.call_count, 6)

    @patch.object(main, "ai", True)
    @patch.object(main.advisor, "advise", return_value="受控建议")
    def test_freight_context(self, advise):
        def run(text):
            return self.client.post(
                "/guide", json=dict(jd=text, city="上海", role="开发", consent=True)
            ).json()

        for text in [
            "与公司签订贷款协议购车跑货运，车辆挂靠公司名下",
            "办理贷款手续后购买指定货车",
            "先签分期付款合同，再买车跑货运",
            "分期36期购买一辆货车",
            "司机须购车并挂靠公司名下",
            "入职必须将自有车辆挂靠到公司名下",
            "不收押金，但须签订贷款合同后购车",
            "先购车跑货运，车款分期偿还",
        ]:
            with self.subTest(jd=text):
                advise.reset_mock()
                result = run(text)
                self.assertTrue(result["risk"])
                self.assertFalse(result["jobs"])
                self.assertIn("暂停投递", result["tip"])
                advise.assert_not_called()

        for text in [
            "无需与公司签订贷款协议购车跑货运，车辆由公司提供",
            "不要求司机分期付款买车，也无需挂靠",
            "无需购车或挂靠公司名下",
            "公司提供货车，司机负责市内货运",
            "公司统一贷款购车，司机仅负责配送",
            "无需向银行办理贷款手续后购车",
            "自带车跑货运，车辆无需挂靠公司",
            "负责审核车辆挂靠资料及贷款协议",
            "负责贷款合同审核，另有购车补贴",
            "自有车辆已挂靠公司名下，负责配送",
            "不强制将自有车辆挂靠到公司名下",
        ]:
            with self.subTest(jd=text):
                advise.reset_mock()
                result = run(text)
                self.assertFalse(result["risk"])
                self.assertTrue(result["jobs"])
                advise.assert_awaited_once()

    @patch.object(main, "ai", True)
    @patch.object(main.advisor, "advise", return_value="受控建议")
    def test_vehicle_payroll(self, advise):
        blocked = [
            "月供从基本工资里扣",
            "月供从基础工资里面扣除",
            "司机基本工资被公司扣月供",
            "从基础工资里扣月供",
            "月供从底薪里扣",
            "司机工资被扣月供",
            "月供从工资里面扣",
            "司机的工资被公司直接扣除月供",
            "驾驶员工资每月被平台代扣月供",
            "工资被单位每月扣月供",
            "月供从底薪里边扣除",
            "月供从司机工资里面被公司扣除",
            "月供，从工资里扣",
            "工资里扣月供2000元",
            "月供从每个月工资里扣除",
            "月供由驾驶员工资承担",
            "每月从劳务报酬里扣月供",
            "月供从每月工资中扣",
            "月供从工资里扣",
            "月供直接从工资里扣",
            "月供从工资里扣，签三年",
            "招聘司机，月供从工资里扣",
            "招聘司机，月供直接从工资里扣",
            "公司提供货车，月供直接从工资里扣，签三年",
            "公司提供货车，月供从工资里扣，签三年",
            "公司配车，每月从工资中代扣车辆月供",
            "车贷每月从底薪中扣除",
            "公司提供面包车，月供3000元由工资代扣",
            "工资里每月扣除车款分期",
            "免费供车，但月供仍从工资里扣",
        ]
        normal = [
            "月供不会从基本工资里扣",
            "不得从基础工资里扣月供",
            "房贷月供从基本工资里扣",
            "基础工资代扣社保和个税",
            "司机工资不会被公司扣月供",
            "禁止司机工资被扣月供",
            "月供不从工资里面扣",
            "个人房贷月供从工资里边扣",
            "司机工资被公司代扣房贷月供",
            "工资被公司扣除社保和公积金",
            "公司承担月供，工资里面被公司代扣个税",
            "月供，不由驾驶员工资承担",
            "禁止每月从劳务报酬里扣月供",
            "不得从每个月工资里扣月供",
            "个人房贷月供，从工资里扣",
            "住房贷款每月从劳务报酬里扣月供",
            "工资里扣房贷月供2000元",
            "每月从劳务报酬里扣个税",
            "公司承担月供，工资代扣社保",
            "公司提供货车，月供不会从工资里扣",
            "公司提供货车，不从工资里扣月供",
            "公司提供货车，无需承担月供，工资代扣社保",
            "公司免费提供货车，签三年",
            "公司配车，每月从工资里扣社保和公积金",
            "公司提供货车，个人房贷月供从工资里扣",
            "公司提供货车，住房贷款每月从工资中扣除",
            "个人房贷月供直接从工资里扣",
            "招聘司机，工资代扣个税、社保和公积金",
            "公司提供货车，月供由公司承担，从工资扣个人所得税",
            "不得从工资中代扣车贷",
        ]
        for mark in ",、：:":
            blocked.extend([f"月供{mark}从工资里扣", f"工资里扣{mark}月供"])
        for mark in "。.!！?？；;":
            normal.extend([f"月供{mark}从工资里扣", f"工资里扣{mark}月供"])
            for prefix in ("房贷", "公司配车"):
                self.assertEqual(
                    main.payroll_risk(f"{prefix}{mark}工资里扣月供"), "工资代扣月供"
                )
        for text in blocked + normal:
            with self.subTest(jd=text):
                advise.reset_mock()
                result = self.client.post(
                    "/guide", json=dict(jd=text, city="上海", role="开发", consent=True)
                ).json()
                if text in blocked:
                    self.assertTrue(result["risk"])
                    self.assertFalse(result["jobs"])
                    self.assertIn("暂停投递", result["tip"])
                    advise.assert_not_called()
                else:
                    self.assertFalse(result["risk"])
                    self.assertTrue(result["jobs"])
                    advise.assert_awaited_once()
