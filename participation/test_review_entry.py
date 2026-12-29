#!/usr/bin/env python3
"""Review entry (Funayama's decision, 2026-12-29): a thread enters
review at 50+ posts after 7 days without a post; the ten initial
research threads follow the same condition. Before entry no points
or grant credits arise; after entry the existing manual review
flow evaluates earlier posts retroactively."""
import os, sqlite3, sys, tempfile, unittest
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import participation as P
import app as A
import seed as seed_mod

BASE = datetime(2026, 12, 1, tzinfo=timezone.utc)
ACCEPT_ALL = lambda p: "判定: 可決\n新規研究: 可決\n反証: 可決\n証拠: 可決"


def insert_posts(db, prop_id, pid, count, last_at, start=0):
    """Insert `count` posts ending at last_at (1 minute apart)."""
    con = sqlite3.connect(db)
    for i in range(count):
        ts = (last_at - timedelta(minutes=count - 1 - i)).isoformat()
        con.execute(
            "INSERT INTO discussion_posts(id,proposal_id,participant_id,"
            "author_type,category,body,evidence_url,important,"
            "created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (f"entry-post-{prop_id}-{start + i}", prop_id, pid, "human",
             "evidence",
             "証拠の提示です。出典と再現手順を詳しく述べます。" * 4,
             "https://example.com/evidence", 0, ts, ts))
    con.commit(); con.close()


class TestReviewEntryStatus(unittest.TestCase):
    def test_49_posts_never_enters(self):
        st = P.review_entry_status(49, BASE, at=BASE + timedelta(days=30))
        self.assertFalse(st["eligible"])
        self.assertIsNone(st["eligible_at"])

    def test_50_posts_under_7_days_does_not_enter(self):
        st = P.review_entry_status(
            50, BASE, at=BASE + timedelta(days=6, hours=23))
        self.assertFalse(st["eligible"])
        self.assertEqual(st["eligible_at"],
                         (BASE + timedelta(days=7)).isoformat())

    def test_50_posts_at_7_days_enters(self):
        st = P.review_entry_status(50, BASE, at=BASE + timedelta(days=7))
        self.assertTrue(st["eligible"])
        self.assertEqual(st["post_count"], 50)
        self.assertEqual(st["required_posts"], 50)
        self.assertEqual(st["required_idle_days"], 7)

    def test_no_posts_never_enters(self):
        self.assertFalse(P.review_entry_status(
            0, None, at=BASE + timedelta(days=365))["eligible"])


class TestReviewEntryLifecycle(unittest.TestCase):
    def setUp(self):
        self._saved = os.environ.pop("EXMOS_REVIEW_DEADLINE_POSTPONED", None)
        self.db = os.path.join(tempfile.mkdtemp(), "t.db")
        P.init(self.db)
        self.pid = P.register(self.db, "提案者", "a@example.com", "pw123456")
        P.checkout_test(self.db, self.pid, 12)
        self.prop = P.create_research(
            self.db, self.pid, "知性とは何か", problem="知性の定義が曖昧",
            idempotency_key="entry-1")

    def tearDown(self):
        if self._saved is None:
            os.environ.pop("EXMOS_REVIEW_DEADLINE_POSTPONED", None)
        else:
            os.environ["EXMOS_REVIEW_DEADLINE_POSTPONED"] = self._saved

    def test_entry_thresholds_and_no_points_before_entry(self):
        insert_posts(self.db, self.prop, self.pid, 49, BASE)
        life = P.evaluate_lifecycle(
            self.db, self.prop, at=(BASE + timedelta(days=30)).isoformat())
        self.assertEqual(life["state"], "discussing")
        self.assertFalse(life["review_entered"])
        # 50th post, but only 6 days idle: still discussing.
        insert_posts(self.db, self.prop, self.pid, 1, BASE, start=49)
        life = P.evaluate_lifecycle(
            self.db, self.prop, at=(BASE + timedelta(days=6)).isoformat())
        self.assertEqual(life["state"], "discussing")
        self.assertFalse(life["review_entered"])
        # Review cannot start (without force) before entry, and no
        # points / grant credits have arisen.
        result = P.start_review(
            self.db, self.prop, at=(BASE + timedelta(days=6)).isoformat(),
            gemini_transport=ACCEPT_ALL)
        self.assertFalse(result["started"])
        self.assertIn("review entry condition not met", result["reason"])
        self.assertEqual(P.get_research(self.db, self.prop)["status"],
                         "submitted")
        con = sqlite3.connect(self.db)
        self.assertEqual(con.execute(
            "SELECT COUNT(*) FROM points_ledger").fetchone()[0], 0)
        self.assertEqual(con.execute(
            "SELECT COUNT(*) FROM contribution_evaluations").fetchone()[0], 0)
        con.close()
        balance_before = P.balance(self.db, self.pid)
        # Exactly 7 days idle at 50 posts: entered, even while the
        # old calendar deadlines stay postponed.
        life = P.evaluate_lifecycle(
            self.db, self.prop, at=(BASE + timedelta(days=7)).isoformat())
        self.assertEqual(life["state"], "review_due")
        self.assertTrue(life["review_entered"])
        self.assertTrue(life["deadline_postponed"])
        self.assertEqual(life["post_count"], 50)
        # Entry alone does not run a review or award anything.
        self.assertEqual(P.get_research(self.db, self.prop)["status"],
                         "submitted")
        self.assertEqual(P.balance(self.db, self.pid), balance_before)
        # The existing manual flow now starts without force and
        # evaluates the earlier posts retroactively.
        result = P.start_review(
            self.db, self.prop, at=(BASE + timedelta(days=7)).isoformat(),
            gemini_transport=ACCEPT_ALL)
        self.assertTrue(result["started"])
        self.assertTrue(result["lifecycle"]["review_entered"])
        self.assertTrue(result["contributions"])
        notes = P.list_notifications(self.db, self.pid)
        self.assertTrue(any("審査入り条件" in n["message"]
                            and "遡って評価" in n["message"]
                            for n in notes))

    def test_posting_resumes_returns_to_discussion(self):
        insert_posts(self.db, self.prop, self.pid, 50, BASE)
        entered_at = BASE + timedelta(days=7)
        self.assertTrue(P.evaluate_lifecycle(
            self.db, self.prop, at=entered_at.isoformat())["review_entered"])
        insert_posts(self.db, self.prop, self.pid, 1, entered_at, start=50)
        life = P.evaluate_lifecycle(
            self.db, self.prop,
            at=(entered_at + timedelta(hours=1)).isoformat())
        self.assertEqual(life["state"], "discussing")
        self.assertFalse(life["review_entered"])


class TestReviewEntrySeedThreads(unittest.TestCase):
    def setUp(self):
        self.db = os.path.join(tempfile.mkdtemp(), "t.db")
        seed_mod.seed_initial_research(self.db)

    def test_initial_threads_use_same_condition(self):
        # Long idle alone never enters a seed thread below 50 posts.
        at = (datetime(2026, 12, 22, tzinfo=timezone.utc)
              + timedelta(days=60)).isoformat()
        for n in range(1, 11):
            life = P.evaluate_lifecycle(
                self.db, f"seed-research-{n:02d}", at=at)
            self.assertFalse(life["review_entered"], n)
            self.assertEqual(life["state"], "discussing", n)
        # Topping a seed thread up to 50 posts applies the same
        # 7-day rule as any other thread.
        prop = "seed-research-01"
        existing = P.get_research(self.db, prop)["post_count"]
        self.assertLess(existing, 50)
        # Seed posts are dated 2026-12-22; top up after that.
        last = datetime(2027, 1, 10, tzinfo=timezone.utc)
        insert_posts(self.db, prop, "exmos-seed", 50 - existing, last)
        self.assertFalse(P.evaluate_lifecycle(
            self.db, prop,
            at=(last + timedelta(days=6)).isoformat())["review_entered"])
        life = P.evaluate_lifecycle(
            self.db, prop, at=(last + timedelta(days=7)).isoformat())
        self.assertTrue(life["review_entered"])
        self.assertEqual(life["state"], "review_due")


class TestReviewEntryDisplayAndTerms(unittest.TestCase):
    def test_display_ja_en(self):
        self.assertIn("投稿が50件以上", A.deadline_postponed_notice("ja"))
        self.assertIn("初期研究10本も同じ条件",
                      A.deadline_postponed_notice("ja"))
        self.assertIn("50 or more posts",
                      A.deadline_postponed_notice("en"))
        self.assertIn("審査入り前は貢献ポイント・付与クレジットは発生せず",
                      A.review_postponement_note("ja"))
        self.assertIn("遡って評価", A.review_postponement_note("ja"))
        self.assertIn("retroactively", A.review_postponement_note("en"))
        item = {"id": "x", "title": "研究", "problem": "問い", "body": "",
                "status": "submitted", "participant": "提案者",
                "participant_count": 3, "post_count": 50,
                "last_activity": "2026-12-01T00:00:00+00:00",
                "review_entered": True}
        self.assertIn("審査入り（審査開始待ち）",
                      A.research_cards([item], "ja"))
        self.assertIn("Entered review (awaiting start)",
                      A.research_cards([item], "en"))

    def test_terms_record_entry_condition(self):
        legal = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             "..", "docs", "legal")
        def read(name):
            with open(os.path.join(legal, name), encoding="utf-8") as f:
                return f.read()
        self.assertIn("第1.8版", read("TERMS.md"))
        self.assertIn("投稿が50件以上となり、最後の投稿から7日間",
                      read("TERMS.md"))
        self.assertIn("初期研究10本も同じ条件", read("TERMS.md"))
        self.assertIn("50 or more posts", read("TERMS_EN.md"))
        self.assertIn("第1.7版", read("CREDITS.md"))
        self.assertIn("50 or more posts", read("CREDITS_EN.md"))
        self.assertEqual(P.LEGAL_VERSIONS["terms"], "1.8")
        self.assertEqual(P.LEGAL_VERSIONS["credits"], "1.7")


if __name__ == "__main__":
    unittest.main()
