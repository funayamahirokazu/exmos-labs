"""Friendly HTML error pages instead of raw JSON screens.

Reported 2026-12-22: during login a "command screen" (raw JSON / error
string) sometimes appeared. Browser page/form requests must get a
plain-language HTML error page (ja/en) with retry guidance, while
API/JSON clients keep receiving JSON error bodies unchanged.
"""
import http.client, json, os, sys, tempfile, threading, unittest
from http.server import ThreadingHTTPServer
from urllib.parse import urlencode
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import participation as P
import app as A

HTML = {"Accept": "text/html,application/xhtml+xml"}
FORM = {"Content-Type": "application/x-www-form-urlencoded",
        "Accept": "text/html"}


class TestErrorPages(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "test.db")
        P.init(self.db)
        P.register(self.db, "U", "u@example.com", "pw123456")
        self.server = ThreadingHTTPServer(("127.0.0.1", 0),
                                          A.make_handler(self.db))
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever,
                         daemon=True).start()

    def tearDown(self):
        self.server.shutdown(); self.tmp.cleanup()

    def req(self, method, path, body=None, headers=None):
        con = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        con.request(method, path, body=body, headers=headers or {})
        r = con.getresponse(); data = r.read().decode("utf-8", "replace")
        return r.status, dict(r.getheaders()), data

    def test_404_browser_gets_html_page_not_json(self):
        status, headers, body = self.req("GET", "/no-such-page?lang=ja",
                                         headers=HTML)
        self.assertEqual(status, 404)
        self.assertIn("text/html", headers["Content-Type"])
        self.assertIn("お探しのページが見つかりませんでした", body)
        self.assertIn("/login?lang=ja", body)
        self.assertNotIn('{"error"', body)

    def test_404_api_client_keeps_json(self):
        status, headers, body = self.req(
            "GET", "/no-such-page", headers={"Accept": "application/json"})
        self.assertEqual(status, 404)
        self.assertEqual(json.loads(body), {"error": "not found"})

    def test_missing_research_browser_404_html_en(self):
        status, _, body = self.req("GET", "/research/nope?lang=en",
                                   headers=HTML)
        self.assertEqual(status, 404)
        self.assertIn("was not found", body)

    def test_login_wrong_password_redirects_with_message(self):
        status, headers, _ = self.req(
            "POST", "/login",
            urlencode({"email": "u@example.com", "password": "wrong",
                       "lang": "ja"}), FORM)
        self.assertEqual(status, 303)
        self.assertIn("/login?lang=ja&error=login", headers["Location"])
        status, _, body = self.req("GET", headers["Location"], headers=HTML)
        self.assertEqual(status, 200)
        self.assertIn("ログインに失敗しました", body)
        self.assertIn("もう一度お試しください", body)

    def test_login_wrong_password_json_api_unchanged(self):
        status, _, body = self.req(
            "POST", "/login",
            json.dumps({"email": "u@example.com", "password": "wrong"}),
            {"Content-Type": "application/json"})
        self.assertEqual(status, 400)
        self.assertIn("invalid email or password", json.loads(body)["error"])

    def test_oauth_error_param_shows_message_ja_en(self):
        _, _, body = self.req("GET", "/login?lang=ja&error=oauth",
                              headers=HTML)
        self.assertIn("ログインに失敗しました", body)
        _, _, body = self.req("GET", "/login?lang=en&error=oauth",
                              headers=HTML)
        self.assertIn("Login failed", body)
        self.assertIn("Please try again", body)

    def test_oauth_not_configured_browser_html_api_json(self):
        for var in ("EXMOS_GOOGLE_CLIENT_ID", "EXMOS_GOOGLE_CLIENT_SECRET"):
            os.environ.pop(var, None)
        status, headers, body = self.req("GET", "/auth/google?lang=ja",
                                         headers=HTML)
        self.assertEqual(status, 503)
        self.assertIn("text/html", headers["Content-Type"])
        self.assertIn("別の方法でログインしてください", body)
        status, _, body = self.req(
            "GET", "/auth/google", headers={"Accept": "application/json"})
        self.assertEqual(status, 503)
        self.assertIn("not configured", json.loads(body)["error"])

    def test_oauth_callback_provider_error_redirects_to_login(self):
        os.environ["EXMOS_GOOGLE_CLIENT_ID"] = "test-id"
        os.environ["EXMOS_GOOGLE_CLIENT_SECRET"] = "test-secret"
        self.addCleanup(os.environ.pop, "EXMOS_GOOGLE_CLIENT_ID", None)
        self.addCleanup(os.environ.pop, "EXMOS_GOOGLE_CLIENT_SECRET", None)
        status, headers, _ = self.req(
            "GET", "/auth/google/callback?error=access_denied&lang=en",
            headers=HTML)
        self.assertEqual(status, 303)
        self.assertIn("/login?lang=en&error=oauth", headers["Location"])

    def test_form_post_error_is_html_not_json(self):
        # Consent POST without a session (e.g. session expired mid-login).
        status, headers, body = self.req(
            "POST", "/consent",
            urlencode({"lang": "ja", "agree_terms": "1",
                       "confirm_eligibility": "1", "csrf": "x"}), FORM)
        self.assertEqual(status, 403)
        self.assertIn("text/html", headers["Content-Type"])
        self.assertIn("ログインが必要です", body)
        self.assertNotIn('{"error"', body)

    def test_admin_api_errors_stay_json(self):
        os.environ.pop("EXMOS_ADMIN_TOKEN", None)
        status, _, body = self.req("GET", "/admin", headers=HTML)
        self.assertEqual(status, 503)
        self.assertIn("admin disabled", json.loads(body)["error"])


if __name__ == "__main__":
    unittest.main()
