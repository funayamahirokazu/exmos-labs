"""My Page history in plain language (Funayama, 2026-12-29).

Purchase / credit / point history used to dump raw JSON (ids, delta,
reason codes, ISO timestamps). The page now shows readable sentences
(ja/en); internal ids and reason codes never reach the screen.
"""
import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import app as A

PAYMENTS = [{"id": "cs_live_secret123", "credits": 1, "amount_jpy": 500,
             "provider": "stripe", "status": "paid",
             "created_at": "2026-12-29T06:15:42.543042+00:00"}]
LEDGER = [
    {"delta": 1, "reason": "stripe:cs_live_secret123",
     "expires_at": "2027-06-07T06:15:42.644427+00:00",
     "created_at": "2026-12-29T06:15:42.644485+00:00"},
    {"delta": 1, "reason": "test_grant:限定テスト運用",
     "expires_at": "2027-05-31T09:40:28+00:00",
     "created_at": "2026-12-22T09:40:28+00:00"},
    {"delta": -1, "reason": "proposal:abc123", "expires_at": "",
     "created_at": "2026-12-30T00:00:00+00:00"},
    {"delta": 1, "reason": "welcome_grant",
     "expires_at": "2027-06-01T00:00:00+00:00",
     "created_at": "2026-12-29T00:00:00+00:00"},
]
POINTS = [{"proposal_id": "xyz", "points": 10,
           "reason": "contribution:research_adopted",
           "created_at": "2027-01-05T00:00:00+00:00"},
          {"proposal_id": "xyz", "points": 2,
           "reason": "contribution:refutation",
           "created_at": "2027-01-06T00:00:00+00:00"}]

class HistoryWordingTest(unittest.TestCase):
    def test_purchase_ja(self):
        html = A.purchase_history_items("ja", PAYMENTS)
        self.assertIn("2026年12月29日 500円で1クレジット購入（支払い済み）", html)
        self.assertNotIn("cs_live", html)

    def test_purchase_en(self):
        html = A.purchase_history_items("en", PAYMENTS)
        self.assertIn("1 credit for ¥500 (Paid)", html)
        self.assertNotIn("cs_live", html)

    def test_credit_ja(self):
        html = A.credit_history_items("ja", LEDGER)
        self.assertIn("+1クレジット（購入、有効期限2027年6月7日）", html)
        self.assertIn("+1クレジット（テスト付与", html)
        self.assertIn("-1クレジット（研究項目の作成）", html)
        self.assertIn("新規参加者の無料付与", html)
        for raw in ("test_grant", "stripe:", "proposal:", "delta", "T06:15"):
            self.assertNotIn(raw, html)

    def test_credit_en(self):
        html = A.credit_history_items("en", LEDGER)
        self.assertIn("+1 credit (Purchase, expires Jun 7, 2027)", html)
        self.assertIn("Test grant", html)
        self.assertNotIn("test_grant", html)

    def test_points_ja_en(self):
        ja = A.point_history_items("ja", POINTS)
        self.assertIn("+10ポイント（立てた研究項目の採択）", ja)
        self.assertIn("+2ポイント（重要な反証の採択）", ja)
        self.assertNotIn("contribution:", ja)
        en = A.point_history_items("en", POINTS)
        self.assertIn("+10 pt (Your research item was adopted)", en)

    def test_empty(self):
        self.assertEqual(A.purchase_history_items("ja", []), "")
        self.assertEqual(A.credit_history_items("ja", []), "")
        self.assertEqual(A.point_history_items("ja", []), "")

if __name__ == "__main__":
    unittest.main()
