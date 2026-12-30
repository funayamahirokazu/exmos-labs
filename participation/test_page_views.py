"""Operator-only page-view counts (2026-12-30).

Funayama asked whether access counts can be seen, operators only.
Counts are day/path aggregates: no IP, user agent, cookie, or
participant id is stored. The admin API is the only way to read
them; nothing is shown on public pages.
"""
import json, os, sys, tempfile, threading, unittest
import urllib.error, urllib.request
from datetime import datetime, timezone
from http.server import ThreadingHTTPServer
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import participation as P
import app as A

BROWSER_UA = ("Mozilla/5.0 (Linux; Android 16; POCO F7) "
              "AppleWebKit/537.36 Chrome/130 Mobile Safari/537.36")


class TestPageViewCounts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "t.db"); P.init(self.db)

    def tearDown(self):
        P.flush_page_views(self.db)
        self.tmp.cleanup()

    def test_normalize_only_public_pages(self):
        self.assertEqual(P.normalize_page_path("/"), "/")
        self.assertEqual(P.normalize_page_path("/ja"), "/")
        self.assertEqual(P.normalize_page_path("/en"), "/")
        self.assertEqual(P.normalize_page_path("/research/seed-research-01"),
                         "/research/seed-research-01")
        for path in ("/admin", "/admin/access", "/mypage", "/login/../x",
                     "/research/new", "/uploads/x.png", "/auth/github",
                     "/no-such-page", "/research/", "", None):
            self.assertIsNone(P.normalize_page_path(path), path)

    def test_record_and_stats_by_day_and_path(self):
        # 2026-12-30 15:30 UTC is already 2026-12-31 in JST.
        at = datetime(2026, 12, 30, 15, 30, tzinfo=timezone.utc)
        self.assertTrue(P.record_page_view(self.db, "/", at=at))
        self.assertTrue(P.record_page_view(self.db, "/ja", at=at))
        self.assertTrue(P.record_page_view(
            self.db, "/research/seed-research-01", at=at))
        self.assertFalse(P.record_page_view(self.db, "/mypage", at=at))
        stats = P.page_view_stats(self.db, at=at)
        self.assertEqual(stats["today"], "2026-12-31")
        self.assertEqual(stats["recorded_from"], "2026-12-31")
        self.assertEqual(stats["total_views"], 3)
        self.assertEqual(stats["today_views"], 3)
        self.assertEqual(stats["last_7_days_views"], 3)
        self.assertEqual(stats["by_day"],
                         [{"day": "2026-12-31", "views": 3}])
        self.assertEqual(stats["by_path"][0], {"path": "/", "views": 2})

    def test_queue_drops_bots_and_health_checks(self):
        self.assertTrue(P.queue_page_view(self.db, "/", BROWSER_UA))
        for ua in ("python-urllib/3.12", "curl/8.0", "Googlebot/2.1",
                   "Mozilla/5.0 (compatible; UptimeRobot/2.0)", ""):
            self.assertFalse(P.queue_page_view(self.db, "/", ua), ua)
        self.assertFalse(P.queue_page_view(self.db, "/admin", BROWSER_UA))
        stats = P.page_view_stats(self.db)  # flushes the buffer
        self.assertEqual(stats["total_views"], 1)

    def test_no_personal_data_columns(self):
        import memory_hub as mh
        con = mh.connect(self.db)
        cols = [r[1] for r in con.execute(
            "PRAGMA table_info(page_view_counts)")]
        con.close()
        self.assertEqual(cols, ["day", "path", "views"])


class TestAdminAccessEndpoint(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "t.db"); P.init(self.db)
        os.environ["EXMOS_ADMIN_TOKEN"] = "test-admin-token"
        self.server = ThreadingHTTPServer(("127.0.0.1", 0),
                                          A.make_handler(self.db))
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever,
                         daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        P.flush_page_views(self.db)
        self.tmp.cleanup()
        os.environ.pop("EXMOS_ADMIN_TOKEN", None)

    def _get(self, path, headers=None):
        req = urllib.request.Request(self.base + path,
                                     headers=headers or {})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode()

    def test_admin_gate_and_counts(self):
        code, _ = self._get("/admin/access")
        self.assertEqual(code, 401)
        # A normal browser page view is counted...
        code, _ = self._get("/", {"User-Agent": BROWSER_UA,
                                  "Accept": "text/html"})
        self.assertEqual(code, 200)
        # ...a health-check style request is not...
        code, _ = self._get("/", {"User-Agent": "python-urllib/3.12",
                                  "Accept": "text/html"})
        self.assertEqual(code, 200)
        # ...and neither is a 404.
        code, _ = self._get("/no-such-page", {"User-Agent": BROWSER_UA,
                                              "Accept": "text/html"})
        self.assertEqual(code, 404)
        code, body = self._get(
            "/admin/access",
            {"Authorization": "Bearer test-admin-token"})
        self.assertEqual(code, 200)
        stats = json.loads(body)
        self.assertEqual(stats["total_views"], 1)
        self.assertEqual(stats["by_path"], [{"path": "/", "views": 1}])

    def test_counts_not_shown_publicly(self):
        P.record_page_view(self.db, "/")
        code, body = self._get("/", {"User-Agent": BROWSER_UA,
                                     "Accept": "text/html"})
        self.assertEqual(code, 200)
        self.assertNotIn("page_view", body)
        self.assertNotIn("アクセス数", body)


if __name__ == "__main__":
    unittest.main()
