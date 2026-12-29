#!/usr/bin/env python3
"""Global availability (v1.4, Funayama decision 2026-12-27): worldwide
18+ eligibility excl. sanctioned/restricted regions, JPY pricing,
Stripe Managed Payments opt-in, EU/UK immediate-provision consent,
English legal texts + English AI review, self-service password reset
(fail-closed SMTP)."""
import http.client, io, json, os, sqlite3, sys, tempfile, threading, unittest
from http.server import ThreadingHTTPServer
from unittest import mock
from urllib.parse import urlencode, parse_qs
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import participation as P
import app as A
import stripe_checkout as SC

FULL = {"EXMOS_PURCHASE_ENABLED": "1", "EXMOS_STRIPE_CHECKOUT_ENABLED": "1",
        "STRIPE_SECRET_KEY": "sk_test_dummy",
        "STRIPE_WEBHOOK_SECRET": "whsec_dummy",
        "STRIPE_PRICE_1_CREDIT": "price_1",
        "STRIPE_PRICE_12_CREDITS": "price_12",
        "EXMOS_PUBLIC_BASE_URL": "https://example.onrender.com"}
SMTP = {"EXMOS_SMTP_HOST": "smtp.example.com", "EXMOS_SMTP_PORT": "587",
        "EXMOS_SMTP_USER": "user", "EXMOS_SMTP_PASSWORD": "secret",
        "EXMOS_SMTP_FROM": "noreply@example.com"}


class HttpBase(unittest.TestCase):
    def setUp(self):
        self._env = dict(os.environ)
        for k in list(os.environ):
            if k.startswith(("EXMOS_", "STRIPE_")):
                os.environ.pop(k, None)
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "test.db")
        P.init(self.db)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0),
                                          A.make_handler(self.db))
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever,
                         daemon=True).start()

    def tearDown(self):
        self.server.shutdown(); self.tmp.cleanup()
        os.environ.clear(); os.environ.update(self._env)

    def req(self, method, path, body=None, headers=None):
        con = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        con.request(method, path, body=body, headers=headers or {})
        r = con.getresponse(); data = r.read().decode("utf-8", "replace")
        return r.status, dict(r.getheaders()), data

    def register_login(self, email="g@example.com"):
        form = {"name": "G", "email": email, "password": "pw123456",
                "lang": "en", "agree_terms": "1",
                "confirm_eligibility": "1"}
        self.req("POST", "/register", urlencode(form),
                 {"Content-Type": "application/x-www-form-urlencoded"})
        con = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        con.request("POST", "/login",
                    json.dumps({"email": email, "password": "pw123456"}),
                    {"Content-Type": "application/json"})
        r = con.getresponse(); body = json.loads(r.read())
        cookies = [v for k, v in r.getheaders()
                   if k.lower() == "set-cookie"]
        cookie = "; ".join(c.split(";")[0] for c in cookies)
        return cookie, body["csrf"], body["participant_id"]


class TestWordingAndVersions(unittest.TestCase):
    def test_versions_1_4(self):
        # v1.6 terms/v1.5 privacy (2026-12-29): withdrawal deletion request.
        self.assertEqual(P.LEGAL_VERSIONS,
                         {"terms": "1.7", "privacy": "1.5",
                          "tokushoho": "1.4", "credits": "1.6"})

    def test_no_japan_only_wording(self):
        for lang in ("ja", "en"):
            for html in (A.test_operation_notice(lang),
                         A.eligibility_checkbox(lang),
                         A.friendly_error(lang, 400,
                                          "eligibility confirmation")):
                self.assertNotIn("日本国内", html)
                self.assertNotIn("residing in Japan", html)
                self.assertNotIn("in Japan", html)
        self.assertIn("居住国不問", A.eligibility_checkbox("ja"))
        self.assertIn("regardless of country of residence",
                      A.eligibility_checkbox("en"))
        self.assertIn("sanctioned", A.test_operation_notice("en"))

    def test_english_summaries_v14_worldwide(self):
        for key, text in A.LEGAL_SUMMARY_EN.items():
            self.assertIn({"terms": "v1.7", "privacy": "v1.5",
                           "credits/terms": "v1.6"}.get(key, "v1.4"),
                          text, key)
            self.assertNotIn("residing in Japan", text, key)
        self.assertIn("worldwide", A.LEGAL_SUMMARY_EN["terms"])
        self.assertIn("Managed Payments", A.LEGAL_SUMMARY_EN["legal"])
        self.assertIn("withdrawal", A.LEGAL_SUMMARY_EN["credits/terms"])


class TestEnglishLegalPage(unittest.TestCase):
    def test_full_english_when_file_exists_else_fallback(self):
        with tempfile.TemporaryDirectory() as d:
            with mock.patch.object(A, "LEGAL_DIR", d):
                # No EN files: summary + Japanese fallback.
                body = A.legal_page("en", "terms", None)
                self.assertIn("English summary", body)
                self.assertIn("v1.7", body)
                # EN file present: full English text shown.
                with open(os.path.join(d, "TERMS_EN.md"), "w",
                          encoding="utf-8") as f:
                    f.write("# Terms of Use\n\nVersion 1.4 worldwide text.")
                body = A.legal_page("en", "terms", None)
                self.assertIn("worldwide text", body)
                self.assertIn("reference translation", body)
                self.assertNotIn("English summary", body)
                # Japanese page unaffected by EN files.
                with open(os.path.join(d, "TERMS.md"), "w",
                          encoding="utf-8") as f:
                    f.write("# 利用規約\n\n第1.4版")
                self.assertIn("第1.4版", A.legal_page("ja", "terms", None))


class TestImmediateConsent(HttpBase):
    def setUp(self):
        super().setUp()
        os.environ["EXMOS_PURCHASE_ENABLED"] = "1"
        os.environ["EXMOS_MOCK_CHECKOUT_ENABLED"] = "1"

    def test_checkbox_on_confirm_page_bilingual(self):
        session = {"id": "x", "name": "G", "balance": 0}
        ja = A.purchase_confirm_page("ja", session, "csrf", 1)
        en = A.purchase_confirm_page("en", session, "csrf", 1)
        for body in (ja, en):
            self.assertIn("agree_immediate", body)
        self.assertIn("撤回権を失う", ja)
        self.assertIn("withdrawal right", en)

    def test_checkout_test_requires_immediate_consent(self):
        cookie, csrf, pid = self.register_login()
        status, _, body = self.req(
            "POST", "/checkout-test",
            json.dumps({"credits": 1, "csrf": csrf,
                        "agree_purchase": "1"}),
            {"Content-Type": "application/json", "Cookie": cookie})
        self.assertEqual(status, 400)
        self.assertIn("immediate", body)
        self.assertEqual(P.balance(self.db, pid), 1)  # welcome credit
        status, _, _ = self.req(
            "POST", "/checkout-test",
            json.dumps({"credits": 1, "csrf": csrf,
                        "agree_purchase": "1", "agree_immediate": "1"}),
            {"Content-Type": "application/json", "Cookie": cookie})
        self.assertEqual(status, 200)
        self.assertEqual(P.balance(self.db, pid), 2)  # welcome + purchased
        contexts = [r[0] for r in sqlite3.connect(self.db).execute(
            "SELECT context FROM consent_records WHERE participant_id=?",
            (pid,))]
        self.assertTrue(any("purchase_immediate_consent" in c
                            for c in contexts))

    def test_checkout_stripe_requires_immediate_consent(self):
        cookie, csrf, pid = self.register_login()
        os.environ.pop("EXMOS_MOCK_CHECKOUT_ENABLED", None)
        os.environ.update(FULL)
        seen = {}

        def fake_create(pid_, credits, **kw):
            seen["pid"] = pid_; seen["credits"] = credits
            return "https://checkout.stripe.com/c/pay/cs_test_x"
        with mock.patch.object(SC, "create_checkout_session", fake_create):
            status, _, body = self.req(
                "POST", "/checkout-stripe",
                urlencode({"csrf": csrf, "lang": "en", "credits": "1",
                           "agree_purchase": "1"}),
                {"Content-Type": "application/x-www-form-urlencoded",
                 "Cookie": cookie})
            self.assertEqual(status, 400)
            self.assertNotIn("pid", seen)
            status, headers, _ = self.req(
                "POST", "/checkout-stripe",
                urlencode({"csrf": csrf, "lang": "en", "credits": "1",
                           "agree_purchase": "1",
                           "agree_immediate": "1"}),
                {"Content-Type": "application/x-www-form-urlencoded",
                 "Cookie": cookie})
            self.assertEqual(status, 303)
            self.assertEqual(seen, {"pid": pid, "credits": 1})


class TestManagedPayments(unittest.TestCase):
    def _capture(self, env):
        seen = {}

        def opener(req, timeout=None):
            seen["params"] = parse_qs(req.data.decode())
            seen["headers"] = {k.lower(): v
                               for k, v in req.headers.items()}
            return io.BytesIO(json.dumps(
                {"url": "https://checkout.stripe.com/c/pay/cs_x"}).encode())
        SC.create_checkout_session("pid", 1, env=env, opener=opener)
        return seen

    def test_default_off_conventional(self):
        seen = self._capture(dict(FULL))
        self.assertNotIn("managed_payments[enabled]", seen["params"])
        self.assertNotIn("stripe-version", seen["headers"])
        self.assertEqual(seen["params"]["metadata[immediate_consent]"],
                         ["1"])

    def test_opt_in_adds_param_and_version_header(self):
        env = dict(FULL, EXMOS_STRIPE_MANAGED_PAYMENTS="1")
        seen = self._capture(env)
        self.assertEqual(seen["params"]["managed_payments[enabled]"],
                         ["true"])
        self.assertEqual(seen["headers"]["stripe-version"],
                         "2025-03-31.basil")
        self.assertEqual(seen["params"]["metadata[immediate_consent]"],
                         ["1"])

    def test_managed_flag_alone_does_not_enable_purchase(self):
        self.assertFalse(SC.real_purchase_enabled(
            {"EXMOS_STRIPE_MANAGED_PAYMENTS": "1"}))


class TestEnglishReview(unittest.TestCase):
    def test_gemini_prompt_bilingual_verdict_format_kept(self):
        prompts = []

        def transport(prompt):
            prompts.append(prompt)
            return "Rationale in English.\n判定: 可決"
        r = P.review_gemini("What is intelligence?",
                            "An English proposal about experience.",
                            transport=transport)
        self.assertEqual(r["verdict"], "accept")
        self.assertIn("same criteria", prompts[0])
        self.assertIn("判定: 可決", prompts[0])

    def test_contribution_prompt_bilingual_format_kept(self):
        prompts = []
        post = {"category_label": "反証",
                "body": "A decisive counterexample refutes this claim.",
                "evidence_url": "https://example.com"}
        verdicts, _, _ = P._gemini_contribution(
            post, lambda p: prompts.append(p) or
            "新規研究: 否決\n反証: 可決\n証拠: 可決")
        self.assertEqual(verdicts, {"new_research": "reject",
                                    "refutation": "accept",
                                    "evidence": "accept"})
        self.assertIn("same", prompts[0])
        self.assertIn("反証: 可決/否決", prompts[0])

    def test_rule_checker_english_flags(self):
        r = P.review_rule_checker(
            "Plan", "We will delete all records and offer guaranteed "
                    "profit to participants.")
        self.assertEqual(r["verdict"], "reject")
        self.assertIn("Rule 6", r["rationale"])
        self.assertIn("将来利益の約束は禁止", r["rationale"])
        ok = P.review_rule_checker(
            "Intelligence", "Sharing experience between humans and AI "
                            "may reveal what intelligence is. " * 2)
        self.assertEqual(ok["verdict"], "accept")
        self.assertEqual(ok["scores"]["ExMOS適合性"], 5)


class TestPasswordResetSelfService(HttpBase):
    def test_unconfigured_shows_admin_guidance_and_post_fail_closed(self):
        status, _, body = self.req("GET", "/password/forgot?lang=en",
                                   headers={"Accept": "text/html"})
        self.assertEqual(status, 200)
        self.assertIn("administrator issues a reset token", body)
        self.assertNotIn('name=email', body)
        pid = P.register(self.db, "U", "u@example.com", "pw123456")
        status, _, body = self.req(
            "POST", "/password/forgot",
            urlencode({"email": "u@example.com", "lang": "en"}),
            {"Content-Type": "application/x-www-form-urlencoded"})
        self.assertEqual(status, 503)
        rows = sqlite3.connect(self.db).execute(
            "SELECT COUNT(*) FROM password_resets").fetchone()[0]
        self.assertEqual(rows, 0)

    def test_configured_sends_token_generic_response(self):
        os.environ.update(SMTP)
        pid = P.register(self.db, "U", "u@example.com", "old-password")
        sent = []
        with mock.patch.object(
                A, "send_password_reset_email",
                lambda email, token, lang="ja": sent.append((email, token))):
            status, _, body_known = self.req(
                "POST", "/password/forgot",
                urlencode({"email": "u@example.com", "lang": "en"}),
                {"Content-Type": "application/x-www-form-urlencoded"})
            status2, _, body_unknown = self.req(
                "POST", "/password/forgot",
                urlencode({"email": "nobody@example.com", "lang": "en"}),
                {"Content-Type": "application/x-www-form-urlencoded"})
        # Existence is not leaked: identical generic response.
        self.assertEqual((status, body_known), (status2, body_unknown))
        self.assertIn("If that email address is registered", body_known)
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0][0], "u@example.com")
        # The emailed token actually resets the password.
        P.reset_password(self.db, sent[0][1], "new-password")
        self.assertEqual(P.authenticate(self.db, "u@example.com",
                                        "new-password"), pid)

    def test_configured_get_shows_email_form(self):
        os.environ.update(SMTP)
        status, _, body = self.req("GET", "/password/forgot?lang=ja",
                                   headers={"Accept": "text/html"})
        self.assertEqual(status, 200)
        self.assertIn("name=email", body)
        self.assertIn('action="/password/forgot"', body)

    def test_rate_limit(self):
        os.environ.update(SMTP)
        P.register(self.db, "U", "u@example.com", "pw123456")
        with mock.patch.object(A, "send_password_reset_email",
                               lambda *a, **k: None):
            codes = []
            for i in range(7):
                status, _, _ = self.req(
                    "POST", "/password/forgot",
                    urlencode({"email": f"x{i}@example.com", "lang": "en"}),
                    {"Content-Type": "application/x-www-form-urlencoded"})
                codes.append(status)
        self.assertIn(429, codes)

    def test_smtp_configured_requires_all_vars(self):
        self.assertFalse(A.smtp_configured({}))
        for k in SMTP:
            env = {x: v for x, v in SMTP.items() if x != k}
            self.assertFalse(A.smtp_configured(env), k)
        self.assertTrue(A.smtp_configured(SMTP))
        self.assertFalse(A.smtp_configured(dict(SMTP,
                                               EXMOS_SMTP_PORT="abc")))
        with self.assertRaises(PermissionError):
            A.send_password_reset_email("u@example.com", "tok", env={})

    def test_send_email_bilingual_no_secret_in_message(self):
        captured = {}

        class FakeSMTP:
            def __init__(self, host, port, timeout=None):
                captured["host"] = host; captured["port"] = port
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def starttls(self): captured["tls"] = True
            def login(self, user, password):
                captured["login"] = (user, password)
            def send_message(self, msg): captured["msg"] = msg
        A.send_password_reset_email("u@example.com", "token-123", "en",
                                    env=dict(SMTP), smtp_factory=FakeSMTP)
        body = captured["msg"].get_content()
        self.assertIn("token-123", body)
        self.assertIn("パスワード再設定", body)
        self.assertIn("password reset", body.lower())
        self.assertNotIn(SMTP["EXMOS_SMTP_PASSWORD"], body)
        self.assertTrue(captured["tls"])


class TestEligibilityContext(HttpBase):
    def test_register_records_worldwide_eligibility(self):
        cookie, csrf, pid = self.register_login()
        contexts = [r[0] for r in sqlite3.connect(self.db).execute(
            "SELECT context FROM consent_records WHERE participant_id=?",
            (pid,))]
        self.assertTrue(any(
            "eligibility:age18+_worldwide_excl_sanctioned" in c
            for c in contexts))
        self.assertTrue(P.has_current_consent(self.db, pid))


if __name__ == "__main__":
    unittest.main()
