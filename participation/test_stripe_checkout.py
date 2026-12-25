import io, json, os, sys, tempfile, unittest, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import participation as P
import stripe_checkout as SC
import stripe_webhook as W

FULL = {"EXMOS_PURCHASE_ENABLED": "1", "EXMOS_STRIPE_CHECKOUT_ENABLED": "1",
        "STRIPE_SECRET_KEY": "sk_test_dummy", "STRIPE_WEBHOOK_SECRET": "whsec_dummy",
        "STRIPE_PRICE_1_CREDIT": "price_1", "STRIPE_PRICE_12_CREDITS": "price_12",
        "EXMOS_PUBLIC_BASE_URL": "https://example.onrender.com"}

class TestRealCheckoutGate(unittest.TestCase):
    def test_disabled_by_default(self):
        self.assertFalse(SC.real_purchase_enabled({}))
        with self.assertRaises(PermissionError):
            SC.create_checkout_session("pid", 1, env={})
    def test_mock_flag_blocks_real(self):
        env = dict(FULL, EXMOS_MOCK_CHECKOUT_ENABLED="1")
        self.assertFalse(SC.real_purchase_enabled(env))
    def test_missing_key_blocks(self):
        for k in SC.REQUIRED_ENV:
            env = {x: v for x, v in FULL.items() if x != k}
            self.assertFalse(SC.real_purchase_enabled(env), k)
    def test_create_session_params(self):
        seen = {}
        def opener(req, timeout=None):
            seen["url"] = req.full_url
            seen["params"] = urllib.parse.parse_qs(req.data.decode())
            seen["auth"] = req.headers.get("Authorization")
            return io.BytesIO(json.dumps(
                {"url": "https://checkout.stripe.com/c/pay/cs_test_x"}).encode())
        url = SC.create_checkout_session("pid123", 12, env=FULL, opener=opener)
        self.assertTrue(url.startswith("https://checkout.stripe.com/"))
        p = seen["params"]
        self.assertEqual(p["metadata[participant_id]"], ["pid123"])
        self.assertEqual(p["client_reference_id"], ["pid123"])
        self.assertEqual(p["metadata[credits]"], ["12"])
        self.assertEqual(p["line_items[0][price]"], ["price_12"])
        self.assertEqual(seen["auth"], "Bearer sk_test_dummy")

class TestWebhookMetadataValidation(unittest.TestCase):
    def setUp(self):
        self.db = os.path.join(tempfile.mkdtemp(), "t.db"); P.init(self.db)
        self.pid = P.register(self.db, "参加者", "c@example.com", "pw123456")
    def event(self, obj):
        return {"id": "evt_" + obj["id"], "type": "checkout.session.completed",
                "data": {"object": obj}}
    def test_client_reference_id_grants(self):
        r = W.handle_event(self.db, self.event(
            {"id": "cs_ref", "payment_status": "paid", "amount_total": 500,
             "currency": "jpy", "client_reference_id": self.pid, "metadata": {}}))
        self.assertEqual(r["credits"], 1)
    def test_unknown_participant_rejected(self):
        r = W.handle_event(self.db, self.event(
            {"id": "cs_bad", "payment_status": "paid", "amount_total": 500,
             "currency": "jpy", "metadata": {"participant_id": "nobody"}}))
        self.assertFalse(r["handled"])
    def test_credits_mismatch_rejected(self):
        r = W.handle_event(self.db, self.event(
            {"id": "cs_mis", "payment_status": "paid", "amount_total": 500,
             "currency": "jpy",
             "metadata": {"participant_id": self.pid, "credits": "12"}}))
        self.assertFalse(r["handled"]); self.assertEqual(P.balance(self.db, self.pid), 0)
    def test_currency_mismatch_rejected(self):
        r = W.handle_event(self.db, self.event(
            {"id": "cs_cur", "payment_status": "paid", "amount_total": 500,
             "currency": "usd", "metadata": {"participant_id": self.pid}}))
        self.assertFalse(r["handled"])

if __name__ == "__main__":
    unittest.main()
