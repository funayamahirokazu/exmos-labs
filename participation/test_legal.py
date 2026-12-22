import http.client, json, os, sys, tempfile, threading, unittest
from http.server import ThreadingHTTPServer
from urllib.parse import urlencode
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import participation as P
import app as A

class LegalBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "test.db")
        P.init(self.db)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), A.make_handler(self.db))
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
    def tearDown(self):
        self.server.shutdown(); self.tmp.cleanup()
    def req(self, method, path, body=None, headers=None):
        con = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        con.request(method, path, body=body, headers=headers or {})
        r = con.getresponse(); data = r.read().decode("utf-8", "replace")
        return r.status, dict(r.getheaders()), data
    def login_cookie(self, email="u@example.com", agree=True):
        form = {"name": "U", "email": email, "password": "pw123456", "lang": "ja"}
        if agree: form["agree_terms"] = "1"
        self.req("POST", "/register", urlencode(form),
                 {"Content-Type": "application/x-www-form-urlencoded"})
        con = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        con.request("POST", "/login",
                    json.dumps({"email": email, "password": "pw123456"}),
                    {"Content-Type": "application/json"})
        r = con.getresponse(); body = json.loads(r.read())
        cookies = [v for k, v in r.getheaders() if k.lower() == "set-cookie"]
        cookie = "; ".join(c.split(";")[0] for c in cookies)
        return cookie, body["csrf"], body["participant_id"]

class TestLegalPages(LegalBase):
    def test_pages_render_with_version_and_footer_links(self):
        for path, needle in [("/terms", "利用規約"), ("/privacy", "プライバシーポリシー"),
                             ("/legal", "特定商取引法に基づく表示"),
                             ("/credits/terms", "クレジット規約")]:
            status, _, body = self.req("GET", path, headers={"Accept": "text/html"})
            self.assertEqual(status, 200, path)
            self.assertIn(needle, body)
            self.assertIn("第1.0版", body)
            self.assertIn("2026年12月22日", body)
        status, _, body = self.req("GET", "/", headers={"Accept": "text/html"})
        for href in ("/terms", "/privacy", "/legal", "/credits/terms"):
            self.assertIn(f'href="{href}?lang=ja"', body)
    def test_english_summary_and_japanese_authoritative(self):
        status, _, body = self.req("GET", "/terms?lang=en",
                                   headers={"Accept": "text/html"})
        self.assertEqual(status, 200)
        self.assertIn("English summary", body)
        self.assertIn("authoritative", body)
    def test_tokushoho_uses_disclosure_on_request(self):
        status, _, body = self.req("GET", "/legal", headers={"Accept": "text/html"})
        self.assertIn("遅滞なく開示", body)
        self.assertIn("500円（税込）", body)

class TestConsent(LegalBase):
    def test_register_without_consent_rejected(self):
        status, _, body = self.req(
            "POST", "/register",
            urlencode({"name": "U", "email": "n@example.com",
                       "password": "pw123456", "lang": "ja"}),
            {"Content-Type": "application/x-www-form-urlencoded"})
        self.assertEqual(status, 400)
        self.assertIn("consent", body)
    def test_register_records_consent_versions(self):
        cookie, csrf, pid = self.login_cookie()
        status = P.consent_status(self.db, pid)
        self.assertTrue(all(v["current"] for v in status.values()))
        self.assertEqual(status["terms"]["agreed_version"],
                         P.LEGAL_VERSIONS["terms"])
        self.assertTrue(status["terms"]["agreed_at"])
    def test_existing_user_without_consent_gated_then_consents(self):
        pid = P.register(self.db, "Old", "old@example.com", "pw123456")
        token, csrf = P.create_session(self.db, pid)
        cookie = f"exmos_session={token}; exmos_csrf={csrf}"
        status, headers, _ = self.req("GET", "/mypage",
                                      headers={"Accept": "text/html",
                                               "Cookie": cookie})
        self.assertEqual(status, 303)
        self.assertIn("/consent", headers["Location"])
        status, _, _ = self.req(
            "POST", "/consent",
            urlencode({"csrf": csrf, "lang": "ja", "agree_terms": "1"}),
            {"Content-Type": "application/x-www-form-urlencoded",
             "Cookie": cookie})
        self.assertEqual(status, 303)
        self.assertTrue(P.has_current_consent(self.db, pid))
        status, _, _ = self.req("GET", "/mypage",
                                headers={"Accept": "text/html", "Cookie": cookie})
        self.assertEqual(status, 200)
    def test_purchase_requires_consent_checkbox(self):
        cookie, csrf, pid = self.login_cookie()
        status, _, body = self.req(
            "POST", "/checkout-test",
            json.dumps({"credits": 1, "csrf": csrf}),
            {"Content-Type": "application/json", "Cookie": cookie})
        self.assertEqual(status, 400)
        self.assertEqual(P.balance(self.db, pid), 0)
        status, _, _ = self.req(
            "POST", "/checkout-test",
            json.dumps({"credits": 1, "csrf": csrf, "agree_purchase": "1"}),
            {"Content-Type": "application/json", "Cookie": cookie})
        self.assertEqual(status, 200)
        self.assertEqual(P.balance(self.db, pid), 1)
        contexts = [r[0] for r in __import__("sqlite3").connect(self.db).execute(
            "SELECT context FROM consent_records WHERE participant_id=?", (pid,))]
        self.assertIn("purchase", contexts)

class TestPasswordReset(LegalBase):
    def test_admin_issued_token_reset_flow(self):
        pid = P.register(self.db, "U", "r@example.com", "old-password")
        # admin endpoint disabled without token
        status, _, _ = self.req("POST", "/admin/password-reset",
                                json.dumps({"email": "r@example.com"}),
                                {"Content-Type": "application/json"})
        self.assertEqual(status, 503)
        os.environ["EXMOS_ADMIN_TOKEN"] = "test-admin-token"
        try:
            status, _, body = self.req(
                "POST", "/admin/password-reset",
                json.dumps({"email": "r@example.com"}),
                {"Content-Type": "application/json",
                 "Authorization": "Bearer test-admin-token"})
            self.assertEqual(status, 200)
            token = json.loads(body)["token"]
        finally:
            os.environ.pop("EXMOS_ADMIN_TOKEN", None)
        status, _, _ = self.req(
            "POST", "/password/reset",
            urlencode({"token": token, "password": "new-password", "lang": "ja"}),
            {"Content-Type": "application/x-www-form-urlencoded"})
        self.assertEqual(status, 303)
        self.assertEqual(P.authenticate(self.db, "r@example.com", "new-password"), pid)
        # token is single-use
        with self.assertRaises(ValueError):
            P.reset_password(self.db, token, "another-password")

class TestAttachmentValidation(LegalBase):
    def test_magic_byte_mismatch_rejected(self):
        handler = A.make_handler(self.db)
        # _save_attachment is an instance method; exercise via HTTP instead:
        cookie, csrf, pid = self.login_cookie()
        P.checkout_test(self.db, pid, 1)
        prop = P.create_research(self.db, pid, "研究", problem="問題")
        boundary = "----exmosboundary"
        payload = (
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"csrf\"\r\n\r\n{csrf}\r\n"
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"lang\"\r\n\r\nja\r\n"
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"category\"\r\n\r\nevidence\r\n"
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"body\"\r\n\r\n証拠です\r\n"
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"attachment\"; "
            f"filename=\"fake.png\"\r\nContent-Type: image/png\r\n\r\n"
            "this is not a png\r\n"
            f"--{boundary}--\r\n").encode()
        status, _, body = self.req(
            "POST", f"/research/{prop}/posts", payload,
            {"Content-Type": f"multipart/form-data; boundary={boundary}",
             "Cookie": cookie})
        self.assertEqual(status, 400)
        self.assertIn("does not match", body)

if __name__ == "__main__":
    unittest.main()
