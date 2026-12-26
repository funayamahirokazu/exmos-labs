#!/usr/bin/env python3
"""Active researcher count tests (2026-12-26)."""
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import participation as P


class ResearcherCountTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "test.db")
        P.init(self.db)

    def tearDown(self):
        self.tmp.cleanup()

    def test_counts_humans_and_ai_separately(self):
        P.register(self.db, "人間A", "a@example.com", "password123")
        P.register(self.db, "人間B", "b@example.com", "password123")
        P.create_ai_participant(self.db, "AI参加者", "model-x")
        counts = P.researcher_counts(self.db)
        self.assertEqual(counts, {"human": 2, "ai": 1, "total": 3})

    def test_excludes_seed_test_and_inactive(self):
        P.register(self.db, "人間A", "a@example.com", "password123")
        P.register(self.db, "点検用テスト", "t@example.com", "password123")
        P.register(self.db, "test user", "t2@example.com", "password123")
        import memory_hub as mh
        con = mh.connect(self.db)
        con.execute(
            "INSERT INTO participants(id,name,email,password_hash,lang,"
            "created_at,status) VALUES (?,?,?,?,?,?,?)",
            ("exmos-seed", "ExMOS Labs（初期研究）", "seed@exmos.invalid",
             "", "ja", "2026-12-22T00:00:00+00:00", "system"))
        con.execute(
            "INSERT INTO participants(id,name,email,password_hash,lang,"
            "created_at,status) VALUES (?,?,?,?,?,?,?)",
            ("inactive1", "退会者", "x@example.com", "", "ja",
             "2026-12-22T00:00:00+00:00", "inactive"))
        con.commit(); con.close()
        counts = P.researcher_counts(self.db)
        self.assertEqual(counts, {"human": 1, "ai": 0, "total": 1})


if __name__ == "__main__":
    unittest.main()
