import json, os, sys, tempfile, threading, unittest, urllib.request, urllib.error
from http.server import ThreadingHTTPServer
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import memory_hub as mh

class TestMemoryHub(unittest.TestCase):
    def setUp(self):
        self.db = os.path.join(tempfile.mkdtemp(), "t.db"); mh.init_db(self.db)
    def test_add_search_supersede(self):
        a = mh.add_memory(self.db, "decision", "無料優先", "まず無料構成で始める", "ceo",
                          source="立ち上げ指示書", tags=["方針"], confidence=0.9)
        self.assertEqual(mh.search_memories(self.db, "無料")[0]["id"], a)
        b = mh.add_memory(self.db, "decision", "無料優先（改訂）", "有料は費用対効果確認後", "ceo", supersedes=a)
        rows = {r["id"]: r for r in mh.search_memories(self.db, "無料")}
        self.assertEqual(rows[a]["status"], "superseded"); self.assertEqual(rows[b]["status"], "active")
    def test_refutation_link(self):
        a = mh.add_memory(self.db, "knowledge", "主張A", "Xである", "research")
        b = mh.add_memory(self.db, "refutation", "反証", "Xでない証拠", "critic")
        mh.link_memories(self.db, b, a, "refutes", "critic")
    def test_task_and_approval_gate(self):
        t = mh.add_task(self.db, "SNS公開", "marketing", approval_required=True)
        self.assertTrue(mh.update_task(self.db, t, "doing"))
        aid = mh.request_approval(self.db, "publish", "SNS投稿の公開", "marketing")
        self.assertEqual(len(mh.list_approvals(self.db)), 1)
        self.assertTrue(mh.decide_approval(self.db, aid, False))
        self.assertEqual(len(mh.list_approvals(self.db)), 0)
        with self.assertRaises(ValueError):
            mh.request_approval(self.db, "unknown", "x", "ceo")
    def test_report_and_export(self):
        mh.add_memory(self.db, "experience", "初日", "組織を立ち上げた", "coo")
        self.assertIn("日次経営レポート", mh.daily_report(self.db))
        out = os.path.join(tempfile.mkdtemp(), "e.jsonl")
        self.assertGreater(mh.export_jsonl(self.db, out), 0)
        json.loads(open(out, encoding="utf-8").readline())

class TestHttpApiFailSafe(unittest.TestCase):
    def setUp(self):
        self.db = os.path.join(tempfile.mkdtemp(), "t.db"); mh.init_db(self.db)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), mh.make_handler(self.db))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
    def tearDown(self):
        self.server.shutdown(); self.server.server_close()
    def _post(self, headers=None):
        req = urllib.request.Request(
            self.base + "/memories",
            data=json.dumps({"type": "knowledge", "title": "t", "body": "b"}).encode(),
            headers={"Content-Type": "application/json", **(headers or {})}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code
    def test_write_refused_without_token_or_opt_in(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("EXMOS_API_TOKEN", None)
            os.environ.pop("EXMOS_ALLOW_UNAUTHENTICATED_LOCAL_API", None)
            self.assertEqual(self._post(), 503)
            self.assertEqual(mh.search_memories(self.db, "t"), [])
    def test_explicit_local_opt_in_allows_write(self):
        env = {"EXMOS_ALLOW_UNAUTHENTICATED_LOCAL_API": "1"}
        with mock.patch.dict(os.environ, env, clear=False):
            os.environ.pop("EXMOS_API_TOKEN", None)
            self.assertEqual(self._post(), 201)
    def test_token_required_and_accepted(self):
        with mock.patch.dict(os.environ, {"EXMOS_API_TOKEN": "sekret"}, clear=False):
            os.environ.pop("EXMOS_ALLOW_UNAUTHENTICATED_LOCAL_API", None)
            self.assertEqual(self._post(), 401)
            self.assertEqual(self._post({"Authorization": "Bearer wrong"}), 401)
            self.assertEqual(self._post({"Authorization": "Bearer sekret"}), 201)
    def test_reads_still_open_locally(self):
        with urllib.request.urlopen(self.base + "/health", timeout=5) as r:
            self.assertEqual(r.status, 200)

if __name__ == "__main__":
    unittest.main()
