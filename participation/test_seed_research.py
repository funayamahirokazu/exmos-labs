#!/usr/bin/env python3
"""Initial research thread seed: idempotency, required elements,
experiment links, and AI provenance fields."""
import os, sqlite3, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import participation as P
import seed as seed_mod

REQUIRED_HEADINGS = ["研究タイトル", "研究の目的", "解決したい問題", "現時点の仮説",
                     "仮説の根拠", "反証すべきポイント", "既存研究・関連理論",
                     "検証方法の候補", "未解決問題", "人間・AIへの参加呼びかけ"]


class SeedResearchTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "test.db")

    def tearDown(self):
        self.tmp.cleanup()

    def test_seed_creates_ten_threads_idempotently(self):
        first = seed_mod.seed_initial_research(self.db)
        self.assertEqual(len(first["threads_created"]), 10)
        second = seed_mod.seed_initial_research(self.db)
        self.assertEqual(second["threads_created"], [])
        self.assertEqual(second["posts_created"], [])
        items = P.list_research(self.db, "discussing")
        titles = [x["title"] for x in items]
        self.assertEqual(len([t for t in titles if t.startswith("研究0") or
                              t.startswith("研究10")]), 10)
        # Threads are not auto-completed/rejected.
        self.assertTrue(all(x["status"] == "submitted" for x in items))

    def test_initial_posts_have_required_elements(self):
        seed_mod.seed_initial_research(self.db)
        for n in range(1, 11):
            item = P.get_research(self.db, f"seed-research-{n:02d}")
            self.assertIsNotNone(item)
            body = item["posts"][0]["body"]
            for heading in REQUIRED_HEADINGS:
                self.assertIn(heading, body, f"research-{n:02d} missing {heading}")
            self.assertEqual(item["posts"][0]["author_type"], "system")

    def test_experiment_links_on_03_04_05(self):
        seed_mod.seed_initial_research(self.db)
        for n in (3, 4):
            item = P.get_research(self.db, f"seed-research-{n:02d}")
            bodies = "\n".join(p["body"] for p in item["posts"])
            for exp in ("Exp-001", "Exp-002", "Exp-003", "Exp-004", "Exp-005"):
                self.assertIn(exp, bodies)
            self.assertIn("知性一般の法則として断定するものではありません", bodies)
        item5 = P.get_research(self.db, "seed-research-05")
        bodies5 = "\n".join(p["body"] for p in item5["posts"])
        self.assertIn("Exp-005", bodies5)
        self.assertIn("Exp-006", bodies5)  # conducted 2026-12-23
        self.assertIn("2026年12月23日にExp-006として実施済み", bodies5)
        self.assertNotIn("Exp-006は未実施", bodies5)
        self.assertNotIn("Exp-006は未実施", item5["verification_request"])

    def test_exp006_wording_correction_preserves_history(self):
        seed_mod.seed_initial_research(self.db)
        # Simulate a pre-existing DB with the old wording.
        con = sqlite3.connect(self.db)
        con.execute("UPDATE proposals SET verification_request=?,body=?"
                    " WHERE id='seed-research-05'",
                    ("Exp-006は未実施であり、今後の課題候補として扱います。",
                     "旧本文：実施済みではありません。"))
        con.execute("UPDATE discussion_posts SET body=?"
                    " WHERE id='seed-post-research-05-00-initial'",
                    ("旧初期投稿：実施済みではありません。",))
        con.commit(); con.close()
        seed_mod.seed_initial_research(self.db)
        item5 = P.get_research(self.db, "seed-research-05")
        self.assertIn("実施済み", item5["verification_request"])
        self.assertNotIn("Exp-006は未実施", item5["verification_request"])
        bodies5 = "\n".join(p["body"] for p in item5["posts"])
        self.assertIn("【訂正・更新】Exp-006は2026年12月23日に実施済み", bodies5)
        con = sqlite3.connect(self.db)
        edits = con.execute("SELECT old_body FROM post_edits"
                            " WHERE post_id='seed-post-research-05-00-initial'").fetchall()
        self.assertEqual(len(edits), 1)
        self.assertIn("旧初期投稿", edits[0][0])  # history kept
        con.close()
        # Idempotent: a second run adds nothing.
        again = seed_mod.seed_initial_research(self.db)
        self.assertEqual(again["posts_created"], [])

    def test_ai_comment_drafts_are_not_posted(self):
        seed_mod.seed_initial_research(self.db)
        con = sqlite3.connect(self.db)
        count = con.execute(
            "SELECT COUNT(*) FROM discussion_posts WHERE body LIKE '%コメント案（未投稿）%'"
        ).fetchone()[0]
        con.close()
        self.assertEqual(count, 0)
        threads, _ = seed_mod.load_seed_data()
        for t in threads:
            self.assertGreaterEqual(len(t["ai_comment_drafts"]), 2)
            for draft in t["ai_comment_drafts"]:
                self.assertIn("コメント案（未投稿）", draft["body"])

    def test_seed_preserves_existing_user_data(self):
        P.init(self.db)
        pid = P.register(self.db, "既存ユーザー", "user@example.com", "password123")
        P.checkout_test(self.db, pid, 1)
        prop = P.create_research(self.db, pid, "既存の研究", body="本文")
        seed_mod.seed_initial_research(self.db)
        self.assertIsNotNone(P.get_research(self.db, prop))
        self.assertEqual(P.balance(self.db, pid), 0)

    def test_ai_post_provenance_fields(self):
        seed_mod.seed_initial_research(self.db)
        pid = P.register(self.db, "AI運用者", "ai@example.com", "password123")
        P.checkout_test(self.db, pid, 1)
        post_id = P.add_post(self.db, pid, "seed-research-01", "refutation",
                             "反証の試み", author_type="ai", author_label="検証AI",
                             ai_model="example-model-1",
                             ai_conditions="独立条件・2026-12-22",
                             verification_status="未検証")
        item = P.get_research(self.db, "seed-research-01")
        post = [p for p in item["posts"] if p["id"] == post_id][0]
        self.assertEqual(post["author_type"], "ai")
        self.assertEqual(post["ai_model"], "example-model-1")
        self.assertEqual(post["verification_status"], "未検証")


if __name__ == "__main__":
    unittest.main()
