import json, os, sys, tempfile, unittest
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

if __name__ == "__main__":
    unittest.main()
