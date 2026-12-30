#!/usr/bin/env python3
"""Discussion condition (Funayama decision, 2026-12-29): anyone with a
past ticket grant history (purchase or grant) may post even with a
balance of 0; no history means read-only. Starting research still
consumes 1 ticket and requires balance."""
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import participation as P
import app as A

class TestDiscussionHistory(unittest.TestCase):
    def setUp(self):
        self.db = os.path.join(tempfile.mkdtemp(), "t.db")
        P.init(self.db)
        self.owner = P.register(self.db, "Owner", "o@example.com", "pw123456")
        P.checkout_test(self.db, self.owner, 12)
        self.prop = P.create_research(self.db, self.owner, "知性とは何か")

    def test_no_history_cannot_post(self):
        pid = P.register(self.db, "New", "n@example.com", "pw123456")
        self.assertFalse(P.can_discuss(self.db, pid))
        with self.assertRaises(ValueError):
            P.add_post(self.db, pid, self.prop, "hypothesis", "意見です")

    def test_spent_all_balance_can_still_post(self):
        # The audit A2 case: buy 1, start research, balance 0, then
        # discuss in the own thread.
        pid = P.register(self.db, "One", "one@example.com", "pw123456")
        P.checkout_test(self.db, pid, 1)
        own = P.create_research(self.db, pid, "自分の研究")
        self.assertEqual(P.balance(self.db, pid), 0)
        self.assertTrue(P.can_discuss(self.db, pid))
        post = P.add_post(self.db, pid, own, "hypothesis", "自分のスレッドで議論")
        self.assertTrue(post)
        self.assertEqual(P.balance(self.db, pid), 0)  # no charge

    def test_grant_history_counts_and_research_still_needs_balance(self):
        pid = P.register(self.db, "Grant", "g@example.com", "pw123456")
        P.grant_test_credit(self.db, pid, 1)
        P.create_research(self.db, pid, "付与で立てた研究")
        self.assertEqual(P.balance(self.db, pid), 0)
        self.assertTrue(P.add_post(self.db, pid, self.prop,
                                   "question", "質問です"))
        with self.assertRaises(ValueError):  # starting needs balance
            P.create_research(self.db, pid, "もう一つ")

    def test_session_can_discuss_flag(self):
        pid = P.register(self.db, "Sess", "s@example.com", "pw123456")
        token, _ = P.create_session(self.db, pid)
        self.assertFalse(P.session_participant(self.db, token)["can_discuss"])
        P.grant_contribution_credit(self.db, pid, "post-x")
        P.create_research(self.db, pid, "研究")
        session = P.session_participant(self.db, token)
        self.assertEqual(session["balance"], 0)
        self.assertTrue(session["can_discuss"])

    def test_wording_updated(self):
        for lang in ("ja", "en"):
            home = A.top_page(self.db, lang, None)
            self.assertNotIn("残高1以上", home)
            self.assertNotIn("balance of 1 or more", home)
        self.assertIn("付与履歴", A.top_page(self.db, "ja", None))
        self.assertIn("ever received tickets",
                      A.top_page(self.db, "en", None))
        self.assertIn("past ticket grant history",
                      A.LEGAL_SUMMARY_EN["terms"])

if __name__ == "__main__":
    unittest.main()
