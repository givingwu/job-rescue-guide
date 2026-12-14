from contextlib import closing
import unittest, sqlite3
from tempfile import TemporaryDirectory
from unittest.mock import patch
from fastapi.testclient import TestClient
from . import main, pilot, demo


class Pilot(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = pilot.Store(tmp.name + "/test.db", demo.samples(), True)
        self.enterContext(patch.object(main, "store", self.store))
        self.client = TestClient(main.app)

    def test_matrix(self):
        for j in list(demo.samples())[:12]:
            jobs = self.client.post(
                "/guide", json=dict(city=j["city"], role=j["title"])
            ).json()["jobs"]
            self.assertEqual([x["job_id"] for x in jobs], [j["job_id"]])
        with closing(sqlite3.connect(self.store.file)) as db, db:
            self.assertEqual(
                dict(db.execute("select status,count(*) from flags group by status")),
                dict(active=12, expired=2, under_review=2),
            )

    def test_report(self):
        for i, reasons in enumerate([["scam_fee"], ["fake", "expired"]]):
            j = list(demo.samples())[i]
            for n, reason in enumerate(reasons):
                r = self.client.post(
                    "/reports",
                    json=dict(
                        job_id=j["job_id"], reason=reason, note="13800000000收费"
                    ),
                ).json()
                hidden = n == len(reasons) - 1
                self.assertEqual(r["status"] == "under_review", hidden)
                self.assertEqual(
                    bool(
                        self.client.post(
                            "/guide", json=dict(city=j["city"], role=j["title"])
                        ).json()["jobs"]
                    ),
                    not hidden,
                )
        with closing(sqlite3.connect(self.store.file)) as db, db:
            self.assertEqual(
                db.execute("select distinct note from reports").fetchall(), [("收费",)]
            )

    def test_source(self):
        for change in [
            dict(source_url="https://www.zhipin.com.evil.invalid/job"),
            dict(source_channel_id="bad"),
            dict(expires_at=pilot.today() + demo.timedelta(days=15)),
        ]:
            with self.assertRaises(ValueError):
                pilot.JobRecord(**(next(demo.samples()) | change))
