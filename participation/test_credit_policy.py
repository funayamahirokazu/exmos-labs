#!/usr/bin/env python3
"""v1.2 credit policy: 160-day validity for newly issued lots, existing
lots keep issuance terms, admin test-credit grant for limited test
operation. Refund-in-principle-not-accepted is a terms/display change;
Stripe refund handling for exceptions stays as before."""
import os, sqlite3, sys, tempfile, unittest
from datetime import datetime, timezone, timedelta
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import participation as P

class CreditPolicyBase(unittest.TestCase):
    def setUp(self):
        self.db = os.path.join(tempfile.mkdtemp(), "t.db")
        P.init(self.db)
        self.pid = P.register(self.db, "U", "u@example.com", "pw123456")
    def days_until(self, iso):
        return (datetime.fromisoformat(iso)
                - datetime.now(timezone.utc)).days

class TestValidity160(CreditPolicyBase):
    def test_constant_is_160(self):
        self.assertEqual(P.CREDIT_VALID_DAYS, 160)
    def test_purchase_lot_expires_in_160_days(self):
        P.checkout_test(self.db, self.pid, 1)
        lot = P.credit_lots(self.db, self.pid)[0]
        self.assertIn(self.days_until(lot["expires_at"]), (159, 160))
    def test_contribution_lot_expires_in_160_days(self):
        r = P.grant_contribution_credit(self.db, self.pid, "post1")
        self.assertIn(self.days_until(r["expires_at"]), (159, 160))
    def test_existing_lot_terms_unchanged(self):
        # Simulate a pre-change lot issued with 180-day terms.
        con = sqlite3.connect(self.db)
        expires = (datetime.now(timezone.utc)
                   + timedelta(days=180)).isoformat()
        con.execute("INSERT INTO credit_ledger VALUES (?,?,?,?,?,?)",
                    ("old1", self.pid, 1, "purchase_test", expires, P.now()))
        con.commit(); con.close()
        P.init(self.db)  # lot sync must not rewrite the expiry
        lots = [l for l in P.credit_lots(self.db, self.pid)
                if l["expires_at"] == expires]
        self.assertEqual(len(lots), 1)
        self.assertEqual(P.balance(self.db, self.pid), 1)

class TestGrantTestCredit(CreditPolicyBase):
    def test_grant_records_reason_and_lot(self):
        r = P.grant_test_credit(self.db, self.pid, 3)
        self.assertEqual(r["granted"], 3)
        self.assertEqual(r["balance"], 3)
        self.assertIn(self.days_until(r["expires_at"]), (159, 160))
        lot = P.credit_lots(self.db, self.pid)[0]
        self.assertEqual(lot["kind"], "test_grant")
        reasons = [row[0] for row in sqlite3.connect(self.db).execute(
            "SELECT reason FROM credit_ledger WHERE participant_id=?",
            (self.pid,))]
        self.assertIn("test_grant:限定テスト運用", reasons)
    def test_grant_enables_discussion_balance(self):
        self.assertEqual(P.balance(self.db, self.pid), 0)
        P.grant_test_credit(self.db, self.pid, 1)
        self.assertGreaterEqual(P.balance(self.db, self.pid), 1)
    def test_grant_validation(self):
        with self.assertRaises(ValueError):
            P.grant_test_credit(self.db, self.pid, 0)
        with self.assertRaises(ValueError):
            P.grant_test_credit(self.db, "nope", 1)
        with self.assertRaises(ValueError):
            P.grant_test_credit(self.db, self.pid, 1, reason="")

if __name__ == "__main__":
    unittest.main()
