import hashlib, hmac, json, os, sys, tempfile, time, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import participation as P
import stripe_webhook as W

class TestWebhook(unittest.TestCase):
    def setUp(self):
        self.db = os.path.join(tempfile.mkdtemp(), "t.db"); P.init(self.db)
        self.pid = P.register(self.db, "参加者", "w@example.com", "pw")
    def event(self, amount=5000, sid="cs_test_1"):
        return {"type": "checkout.session.completed",
                "data": {"object": {"id": sid, "payment_status": "paid",
                                    "amount_total": amount,
                                    "metadata": {"participant_id": self.pid}}}}
    def test_grant_and_idempotent(self):
        r = W.handle_event(self.db, self.event())
        self.assertEqual((r["credits"], r["balance"]), (12, 12))
        r2 = W.handle_event(self.db, self.event())
        self.assertTrue(r2["duplicate"]); self.assertEqual(P.balance(self.db, self.pid), 12)
    def test_signature(self):
        payload = b'{"type":"x"}'; secret = "whsec_test"; ts = str(int(time.time()))
        sig = hmac.new(secret.encode(), f"{ts}.".encode() + payload, hashlib.sha256).hexdigest()
        self.assertTrue(W.verify_signature(payload, f"t={ts},v1={sig}", secret))
        self.assertFalse(W.verify_signature(payload, f"t={ts},v1=bad", secret))

if __name__ == "__main__":
    unittest.main()
