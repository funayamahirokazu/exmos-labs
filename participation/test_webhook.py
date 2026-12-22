import hashlib, hmac, json, os, sys, tempfile, time, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import participation as P
import stripe_webhook as W

class TestWebhook(unittest.TestCase):
    def setUp(self):
        self.db = os.path.join(tempfile.mkdtemp(), "t.db"); P.init(self.db)
        self.pid = P.register(self.db, "参加者", "w@example.com", "pw123456")
    def event(self, amount=5000, sid="cs_test_1"):
        return {"id": "evt_checkout_" + sid, "type": "checkout.session.completed",
                "data": {"object": {"id": sid, "payment_status": "paid",
                                    "amount_total": amount,
                                    "payment_intent": "pi_" + sid,
                                    "metadata": {"participant_id": self.pid}}}}
    def refund_event(self, refunded, amount=5000, sid="cs_test_1", eid="evt_refund_1"):
        return {"id": eid, "type": "charge.refunded",
                "data": {"object": {"id": "ch_" + sid, "payment_intent": "pi_" + sid,
                                    "amount": amount, "amount_refunded": refunded}}}
    def dispute_event(self, etype="charge.dispute.created", sid="cs_test_1",
                      eid="evt_dispute_1", status="needs_response"):
        return {"id": eid, "type": etype,
                "data": {"object": {"id": "dp_" + sid, "charge": "ch_" + sid,
                                    "payment_intent": "pi_" + sid,
                                    "reason": "fraudulent", "status": status}}}
    def test_grant_and_idempotent(self):
        r = W.handle_event(self.db, self.event())
        self.assertEqual((r["credits"], r["balance"]), (12, 12))
        r2 = W.handle_event(self.db, self.event())
        self.assertTrue(r2["duplicate"]); self.assertEqual(P.balance(self.db, self.pid), 12)
    def test_full_refund_revokes_unused(self):
        W.handle_event(self.db, self.event())
        r = W.handle_event(self.db, self.refund_event(5000))
        self.assertEqual((r["revoked"], r["shortfall"], r["balance"]), (12, 0, 0))
        # Same event again: idempotent, no double revoke.
        r2 = W.handle_event(self.db, self.refund_event(5000))
        self.assertTrue(r2["duplicate"]); self.assertEqual(P.balance(self.db, self.pid), 0)
    def test_partial_refund_proportional_and_cumulative(self):
        W.handle_event(self.db, self.event())
        r = W.handle_event(self.db, self.refund_event(2500))
        self.assertEqual((r["revoked"], r["balance"]), (6, 6))
        r = W.handle_event(self.db, self.refund_event(5000, eid="evt_refund_2"))
        self.assertEqual((r["revoked"], r["balance"]), (6, 0))
    def test_refund_after_use_never_negative_and_records_shortfall(self):
        W.handle_event(self.db, self.event(amount=500, sid="cs_test_2"))
        P.create_research(self.db, self.pid, "研究", "本文")
        self.assertEqual(P.balance(self.db, self.pid), 0)
        r = W.handle_event(self.db, self.refund_event(500, amount=500, sid="cs_test_2"))
        self.assertEqual((r["revoked"], r["shortfall"], r["balance"]), (0, 1, 0))
        notes = P.list_notifications(self.db, self.pid)
        self.assertTrue(any(n["kind"] == "admin_refund_shortfall" for n in notes))
    def test_dispute_flags_warning_without_suspension(self):
        W.handle_event(self.db, self.event())
        r = W.handle_event(self.db, self.dispute_event())
        self.assertEqual(r["dispute"], "created")
        who = P.participant(self.db, self.pid)
        self.assertIn("chargeback", who.get("warning") or "")
        self.assertEqual(who["status"], "active")  # no automatic suspension
        self.assertEqual(P.balance(self.db, self.pid), 12)
        r2 = W.handle_event(self.db, self.dispute_event())
        self.assertTrue(r2["duplicate"])
        r3 = W.handle_event(self.db, self.dispute_event(
            "charge.dispute.closed", eid="evt_dispute_2", status="won"))
        self.assertEqual(r3["dispute"], "closed")
    def test_refund_unknown_payment(self):
        r = W.handle_event(self.db, self.refund_event(5000, sid="cs_unknown"))
        self.assertFalse(r["handled"])
    def test_signature(self):
        payload = b'{"type":"x"}'; secret = "whsec_test"; ts = str(int(time.time()))
        sig = hmac.new(secret.encode(), f"{ts}.".encode() + payload, hashlib.sha256).hexdigest()
        self.assertTrue(W.verify_signature(payload, f"t={ts},v1={sig}", secret))
        self.assertFalse(W.verify_signature(payload, f"t={ts},v1=bad", secret))

if __name__ == "__main__":
    unittest.main()
