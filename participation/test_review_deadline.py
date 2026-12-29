import os, sys, tempfile, unittest
from datetime import datetime, timedelta
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import participation as P
import app as A

class TestReviewDeadlinePostponed(unittest.TestCase):
    def setUp(self):
        # Default: postponed (env var unset).
        self._saved = os.environ.pop("EXMOS_REVIEW_DEADLINE_POSTPONED", None)
        self.dir = tempfile.mkdtemp(); self.db = os.path.join(self.dir, "t.db")
        P.init(self.db)
        self.pid = P.register(self.db, "提案者", "a@example.com", "pw123456")
        P.checkout_test(self.db, self.pid, 12)
        self.prop = P.create_research(
            self.db, self.pid, "知性とは何か", problem="知性の定義が曖昧",
            hypothesis="経験の共有で理解が深まる", grounds="Exp-003",
            goal="共有の効果", verification_request="反証してください",
            idempotency_key="deadline-1")

    def tearDown(self):
        if self._saved is None:
            os.environ.pop("EXMOS_REVIEW_DEADLINE_POSTPONED", None)
        else:
            os.environ["EXMOS_REVIEW_DEADLINE_POSTPONED"] = self._saved

    def test_default_postponed_old_thread_stays_discussing(self):
        self.assertTrue(P.review_deadline_postponed())
        created = P.get_research(self.db, self.prop)["created_at"]
        base = datetime.fromisoformat(created)
        ends_before = P.get_research(self.db, self.prop)["discussion_ends_at"]
        life = P.evaluate_lifecycle(
            self.db, self.prop, at=(base + timedelta(days=30)).isoformat())
        self.assertEqual(life["state"], "discussing")
        self.assertTrue(life["deadline_postponed"])
        self.assertEqual(life["would_be_state"], "review_due")
        # Deadline data is kept, not deleted or rewritten.
        self.assertEqual(
            P.get_research(self.db, self.prop)["discussion_ends_at"], ends_before)
        self.assertEqual(P.get_research(self.db, self.prop)["status"], "submitted")

    def test_no_automatic_review_but_admin_force_works(self):
        created = P.get_research(self.db, self.prop)["created_at"]
        base = datetime.fromisoformat(created)
        at = (base + timedelta(days=30)).isoformat()
        result = P.start_review(self.db, self.prop, at=at,
                                gemini_transport=lambda p: "判定: 可決")
        self.assertFalse(result["started"])
        self.assertIn("postponed", result["reason"])
        self.assertEqual(P.get_research(self.db, self.prop)["status"], "submitted")
        # Admin manual actions remain available while postponed.
        self.assertTrue(P.extend_discussion(self.db, self.prop))
        forced = P.start_review(self.db, self.prop, at=at, force=True,
                                gemini_transport=lambda p: "判定: 可決")
        self.assertTrue(forced["started"])

    def test_resume_with_env_zero(self):
        os.environ["EXMOS_REVIEW_DEADLINE_POSTPONED"] = "0"
        self.assertFalse(P.review_deadline_postponed())
        created = P.get_research(self.db, self.prop)["created_at"]
        base = datetime.fromisoformat(created)
        life = P.evaluate_lifecycle(
            self.db, self.prop, at=(base + timedelta(days=30)).isoformat())
        self.assertEqual(life["state"], "review_due")
        self.assertFalse(life["deadline_postponed"])

    def test_display_notice_ja_en(self):
        # Display now states the review-entry condition (2026-12-29:
        # 50+ posts and 7 days without a post, initial ten threads
        # included) instead of only the postponement.
        items = P.list_research(self.db, "all")
        self.assertIn("審査入り条件：投稿が50件以上となり、最後の投稿から7日間投稿がない場合に審査入りします（初期研究10本も同じ条件です",
                      A.research_cards(items, "ja"))
        self.assertIn("enters review once it has 50 or more posts",
                      A.research_cards(items, "en"))
        item = P.get_research(self.db, self.prop)
        self.assertIn("審査入り条件：投稿が50件以上",
                      A.thread_page(self.db, "ja", None, "csrf", item, {}))
        self.assertNotIn("審査期限は参加者が増えるまで先送り中",
                         A.research_cards(items, "ja"))

if __name__ == "__main__":
    unittest.main()
