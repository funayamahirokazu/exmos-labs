import os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import participation as P

class TestParticipation(unittest.TestCase):
    def setUp(self):
        self.db = os.path.join(tempfile.mkdtemp(), "t.db"); P.init(self.db)
        self.pid = P.register(self.db, "テスト参加者", "a@example.com", "pw123456")
    def test_credit_flow_and_review(self):
        r = P.checkout_test(self.db, self.pid, 12)
        self.assertEqual((r["amount_jpy"], r["balance"]), (5000, 12))
        prop = P.submit_proposal(self.db, self.pid, "経験から現理を継ぐ仕組み",
            "体験を経験へ、経験を現理へ変換し未来へ継承する知性の営みを提案する。" * 3,
            public_consent=True)
        self.assertEqual(P.balance(self.db, self.pid), 11)
        result = P.run_review(self.db, prop, gemini_transport=lambda p: "判定: 可決。根拠あり。")
        self.assertEqual(result["status"], "accepted")
        # History: legacy 10-point award retired 2026-12-22 (0 points).
        # 2026-12-27 decision: adopted research item awards its creator
        # 10 new-system points, reflected in the ranking.
        self.assertTrue(result["adopted_points"]["granted"])
        self.assertEqual(P.ranking(self.db)[0]["points"], 10)
        self.assertEqual(P.ranking(self.db)[0]["new_points"], 10)
        self.assertEqual(P.ranking(self.db)[0]["legacy_points"], 0)
        self.assertEqual(P.ranking(self.db)[0]["accepted"], 1)
        self.assertEqual(len(P.public_ledger(self.db)), 1)
    def test_insufficient_credits(self):
        with self.assertRaises(ValueError):
            P.submit_proposal(self.db, self.pid, "題", "本文")
    def test_re_review_once(self):
        P.checkout_test(self.db, self.pid, 1)
        prop = P.submit_proposal(self.db, self.pid, "削除する提案", "記録を削除する")
        P.run_review(self.db, prop, gemini_transport=lambda p: "判定: 否決")
        self.assertTrue(P.request_re_review(self.db, prop, "根拠を追加する"))

if __name__ == "__main__":
    unittest.main()
