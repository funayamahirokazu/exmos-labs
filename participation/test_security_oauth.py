import http.client, json, os, sys, tempfile, threading, unittest
from datetime import datetime, timezone, timedelta
from http.server import ThreadingHTTPServer
from unittest import mock
from urllib.parse import urlencode, urlparse, parse_qs
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import participation as P
import app as A
import memory_hub as mh

OAUTH_ENV = {
    "EXMOS_GOOGLE_CLIENT_ID": "google-client",
    "EXMOS_GOOGLE_CLIENT_SECRET": "google-secret",
    "EXMOS_GITHUB_CLIENT_ID": "github-client",
    "EXMOS_GITHUB_CLIENT_SECRET": "github-secret",
}

def google_transport(sub="g-1", email="g@example.com", verified="true",
                     nonce_holder=None):
    def transport(method, url, data, headers):
        if "tokeninfo" not in url and "oauth2.googleapis.com/token" in url:
            assert data["code_verifier"]  # PKCE verifier sent
            return {"id_token": "fake-id-token"}
        if "tokeninfo" in url:
            return {"aud": "google-client",
                    "iss": "https://accounts.google.com",
                    "exp": str(int(datetime.now(timezone.utc).timestamp()) + 600),
                    "nonce": (nonce_holder or {}).get("nonce", ""),
                    "sub": sub, "email": email,
                    "email_verified": verified, "name": "Google User"}
        raise AssertionError(url)
    return transport

def github_transport(uid_=42, email="gh@example.com", verified=True):
    def transport(method, url, data, headers):
        if "login/oauth/access_token" in url:
            return {"access_token": "fake-token"}
        if url.endswith("/user/emails"):
            return [{"email": email, "primary": True, "verified": verified}]
        if url.endswith("/user"):
            return {"id": uid_, "login": "ghuser", "name": "GitHub User",
                    "email": email}
        raise AssertionError(url)
    return transport

class TestPasswordAndLoginLimit(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(); self.db = os.path.join(self.dir, "t.db")
        P.init(self.db)

    def test_new_hash_per_user_salt(self):
        a = P.register(self.db, "A", "a@example.com", "same-password")
        b = P.register(self.db, "B", "b@example.com", "same-password")
        con = mh.connect(self.db)
        hashes = [r[0] for r in con.execute(
            "SELECT password_hash FROM participants ORDER BY email")]
        con.close()
        self.assertTrue(all(h.startswith("pbkdf2_sha256$600000$")
                            for h in hashes))
        self.assertNotEqual(hashes[0], hashes[1])  # different salts
        self.assertEqual(P.authenticate(self.db, "a@example.com",
                                        "same-password"), a)
        with self.assertRaises(ValueError):
            P.authenticate(self.db, "a@example.com", "wrong")

    def test_legacy_hash_migrates_on_login(self):
        pid = P.uid(); con = mh.connect(self.db)
        con.execute("INSERT INTO participants(id,name,email,password_hash,lang,created_at,status) VALUES (?,?,?,?,?,?,?)",
                    (pid, "Legacy", "legacy@example.com", P._hash("oldpw"),
                     "ja", P.now(), "active"))
        con.commit(); con.close()
        self.assertEqual(P.authenticate(self.db, "legacy@example.com",
                                        "oldpw"), pid)
        con = mh.connect(self.db)
        stored = con.execute("SELECT password_hash FROM participants "
                             "WHERE id=?", (pid,)).fetchone()[0]
        con.close()
        self.assertTrue(stored.startswith("pbkdf2_sha256$"))
        # Still logs in with the new hash.
        self.assertEqual(P.authenticate(self.db, "legacy@example.com",
                                        "oldpw"), pid)

    def test_login_lockout(self):
        P.register(self.db, "A", "a@example.com", "correct-password")
        for _ in range(P.LOGIN_ACCOUNT_LIMIT):
            with self.assertRaises(ValueError):
                P.authenticate(self.db, "a@example.com", "wrong",
                               ip="192.0.2.1")
        with self.assertRaises(PermissionError):
            P.authenticate(self.db, "a@example.com", "correct-password",
                           ip="192.0.2.1")

class TestOAuth(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(); self.db = os.path.join(self.dir, "t.db")
        P.init(self.db)
        self.env = mock.patch.dict(os.environ, OAUTH_ENV)
        self.env.start()
    def tearDown(self):
        self.env.stop()

    def begin(self, provider, link=""):
        url = P.begin_oauth(self.db, provider, link_participant_id=link)
        q = parse_qs(urlparse(url).query)
        return url, q["state"][0], q

    def test_google_first_login_and_relogin(self):
        url, state, q = self.begin("google")
        self.assertEqual(q["code_challenge_method"][0], "S256")
        self.assertIn("nonce", q)
        holder = {"nonce": q["nonce"][0]}
        pid = P.complete_oauth(self.db, "google", "code", state,
                               transport=google_transport(nonce_holder=holder))
        self.assertEqual(P.participant(self.db, pid)["email"], "g@example.com")
        # Re-login resolves to the same participant.
        url, state, q = self.begin("google")
        holder = {"nonce": q["nonce"][0]}
        again = P.complete_oauth(self.db, "google", "code", state,
                                 transport=google_transport(nonce_holder=holder))
        self.assertEqual(again, pid)

    def test_github_first_login(self):
        url, state, q = self.begin("github")
        pid = P.complete_oauth(self.db, "github", "code", state,
                               transport=github_transport())
        self.assertEqual(P.participant(self.db, pid)["email"],
                         "gh@example.com")
        self.assertEqual(P.linked_providers(self.db, pid)[0]["provider"],
                         "github")

    def test_state_mismatch_rejected(self):
        self.begin("github")
        with self.assertRaises(ValueError):
            P.complete_oauth(self.db, "github", "code", "forged-state",
                             transport=github_transport())

    def test_nonce_mismatch_rejected(self):
        url, state, q = self.begin("google")
        with self.assertRaises(ValueError):
            P.complete_oauth(self.db, "google", "code", state,
                             transport=google_transport(
                                 nonce_holder={"nonce": "wrong"}))

    def test_no_auto_merge_by_email_and_explicit_link(self):
        existing = P.register(self.db, "Existing", "gh@example.com", "pw123456")
        url, state, q = self.begin("github")
        pid = P.complete_oauth(self.db, "github", "code", state,
                               transport=github_transport())
        self.assertNotEqual(pid, existing)  # separate account, no merge
        self.assertNotEqual(P.participant(self.db, pid)["email"],
                            "gh@example.com")
        # Explicit linking while logged in attaches to existing account.
        url, state, q = self.begin("google", link=existing)
        holder = {"nonce": q["nonce"][0]}
        linked = P.complete_oauth(
            self.db, "google", "code", state,
            transport=google_transport(email="gh@example.com",
                                       nonce_holder=holder))
        self.assertEqual(linked, existing)
        self.assertEqual(P.linked_providers(self.db, existing)[0]["provider"],
                         "google")

    def test_unconfigured_provider_disabled(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertFalse(P.oauth_enabled("google"))
            self.assertFalse(P.oauth_enabled("github"))
            with self.assertRaises(ValueError):
                P.begin_oauth(self.db, "google")

class TestHttpSecurity(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(); self.db = os.path.join(self.dir, "t.db")
        P.init(self.db)
        os.environ["EXMOS_UPLOAD_DIR"] = os.path.join(self.dir, "uploads")
        self.saved = {k: os.environ.get(k) for k in
                      list(OAUTH_ENV) + ["EXMOS_ADMIN_TOKEN"]}
        for k in list(OAUTH_ENV) + ["EXMOS_ADMIN_TOKEN"]:
            os.environ.pop(k, None)
        os.environ["EXMOS_PURCHASE_ENABLED"] = "1"
        os.environ["EXMOS_MOCK_CHECKOUT_ENABLED"] = "1"  # developer flag
        self.server = ThreadingHTTPServer(("127.0.0.1", 0),
                                          A.make_handler(self.db))
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever,
                         daemon=True).start()
    def tearDown(self):
        os.environ.pop("EXMOS_PURCHASE_ENABLED", None); os.environ.pop("EXMOS_MOCK_CHECKOUT_ENABLED", None)
        self.server.shutdown()
        for k, v in self.saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    def req(self, method, path, body=None, headers=None):
        con = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        con.request(method, path, body=body, headers=headers or {})
        r = con.getresponse(); data = r.read().decode("utf-8", "replace")
        return r.status, dict(r.getheaders()), data
    def login_cookie(self, email="u@example.com"):
        self.req("POST", "/register",
                 urlencode({"name": "U", "email": email, "password": "pw123456",
                            "lang": "ja", "agree_terms": "1",
                            "confirm_eligibility": "1"}),
                 {"Content-Type": "application/x-www-form-urlencoded"})
        con = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        con.request("POST", "/login",
                    json.dumps({"email": email, "password": "pw123456"}),
                    {"Content-Type": "application/json"})
        r = con.getresponse(); body = json.loads(r.read())
        cookies = [v for k, v in r.getheaders() if k.lower() == "set-cookie"]
        cookie = "; ".join(c.split(";")[0] for c in cookies)
        return cookie, body["csrf"], body["participant_id"]

    def test_unauthenticated_legacy_apis_rejected(self):
        for path, payload in [
                ("/checkout-test", {"participant_id": "x", "credits": 1}),
                ("/proposals", {"participant_id": "x", "title": "t",
                                "body": "b"})]:
            status, _, _ = self.req("POST", path, json.dumps(payload),
                                    {"Content-Type": "application/json"})
            self.assertEqual(status, 403, path)
        status, _, _ = self.req("POST", "/review",
                                json.dumps({"proposal_id": "x"}),
                                {"Content-Type": "application/json"})
        self.assertEqual(status, 503)  # admin disabled when unconfigured

    def test_other_participant_id_rejected_self_ok(self):
        cookie, csrf, pid = self.login_cookie()
        other = P.register(self.db, "Other", "o@example.com", "pw123456")
        status, _, _ = self.req(
            "POST", "/checkout-test",
            json.dumps({"participant_id": other, "credits": 1,
                        "csrf": csrf}),
            {"Content-Type": "application/json", "Cookie": cookie})
        self.assertEqual(status, 403)
        self.assertEqual(P.balance(self.db, other), 0)
        status, _, body = self.req(
            "POST", "/checkout-test",
            json.dumps({"credits": 1, "csrf": csrf, "agree_purchase": "1",
                        "agree_immediate": "1"}),
            {"Content-Type": "application/json", "Cookie": cookie})
        self.assertEqual(status, 200)
        self.assertEqual(P.balance(self.db, pid), 2)  # welcome + purchased

    def test_admin_disabled_then_requires_token(self):
        status, _, body = self.req("GET", "/admin")
        self.assertEqual(status, 503)
        self.assertIn("EXMOS_ADMIN_TOKEN", body)
        os.environ["EXMOS_ADMIN_TOKEN"] = "test-admin-token"
        try:
            status, _, _ = self.req("GET", "/admin")
            self.assertEqual(status, 401)
            status, _, _ = self.req(
                "GET", "/admin",
                headers={"Authorization": "Bearer wrong"})
            self.assertEqual(status, 401)
            status, _, _ = self.req(
                "GET", "/admin",
                headers={"Authorization": "Bearer test-admin-token"})
            self.assertEqual(status, 200)
        finally:
            os.environ.pop("EXMOS_ADMIN_TOKEN", None)

    def test_oauth_buttons_hidden_when_unconfigured_shown_when_set(self):
        status, _, body = self.req("GET", "/login",
                                   headers={"Accept": "text/html"})
        self.assertEqual(status, 200)
        self.assertNotIn("/auth/google", body)
        self.assertNotIn("/auth/github", body)
        status, _, _ = self.req("GET", "/auth/google")
        self.assertEqual(status, 503)
        with mock.patch.dict(os.environ, OAUTH_ENV):
            status, _, body = self.req("GET", "/login?lang=en",
                                       headers={"Accept": "text/html"})
            self.assertIn("Log in with Google", body)
            self.assertIn("Log in with GitHub", body)
            status, headers, _ = self.req("GET", "/auth/github")
            self.assertEqual(status, 303)
            self.assertIn("github.com/login/oauth/authorize",
                          headers["Location"])

    def test_security_headers(self):
        status, headers, _ = self.req("GET", "/",
                                      headers={"Accept": "text/html"})
        self.assertEqual(headers.get("X-Frame-Options"), "DENY")
        self.assertIn("frame-ancestors 'none'",
                      headers.get("Content-Security-Policy", ""))
        # Checkout POST redirects to Stripe; CSP must allow it or the
        # browser silently blocks the purchase button (2026-12-29).
        self.assertIn("form-action 'self' https://checkout.stripe.com",
                      headers.get("Content-Security-Policy", ""))

if __name__ == "__main__":
    unittest.main()
