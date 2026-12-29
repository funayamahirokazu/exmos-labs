"""Purchase/payment unavailable notice during free limited test operation.

By default (EXMOS_PURCHASE_ENABLED unset) the credits page, the purchase
confirmation page, and the top-page pricing card must clearly say that
credit purchase/payment is not available yet (ja/en), purchase buttons
must be disabled, and the purchase POST endpoints must refuse with 503.
"""
import http.client, json, os, sys, tempfile, threading, unittest
from http.server import ThreadingHTTPServer
from urllib.parse import urlencode
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import participation as P
import app as A

JA_NOTICE = "現在は無料の限定テスト運用中のため、クレジットの購入・決済はまだご利用いただけません"
EN_NOTICE = "credit purchase and payment are not available yet"


class TestPurchaseUnavailable(unittest.TestCase):
    def setUp(self):
        os.environ.pop("EXMOS_PURCHASE_ENABLED", None)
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

    def req(self, method, path, body=None, headers=None):
        con = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        con.request(method, path, body=body, headers=headers or {})
        r = con.getresponse(); data = r.read().decode("utf-8", "replace")
        return r.status, dict(r.getheaders()), data

    def login_cookie(self):
        form = {"name": "U", "email": "u@example.com",
                "password": "pw123456", "lang": "ja",
                "agree_terms": "1", "confirm_eligibility": "1"}
        self.req("POST", "/register", urlencode(form),
                 {"Content-Type": "application/x-www-form-urlencoded"})
        con = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        con.request("POST", "/login",
                    json.dumps({"email": "u@example.com",
                                "password": "pw123456"}),
                    {"Content-Type": "application/json"})
        r = con.getresponse(); body = json.loads(r.read())
        cookies = [v for k, v in r.getheaders()
                   if k.lower() == "set-cookie"]
        cookie = "; ".join(c.split(";")[0] for c in cookies)
        return cookie, body["csrf"], body["participant_id"]

    def test_credits_page_notice_and_disabled_button(self):
        cookie, csrf, pid = self.login_cookie()
        status, _, body = self.req(
            "GET", "/credits",
            headers={"Accept": "text/html", "Cookie": cookie})
        self.assertEqual(status, 200)
        self.assertIn(JA_NOTICE, body)
        self.assertIn("現在は購入できません", body)
        self.assertIn("disabled", body)
        # Notice sits above the price list (prominent position).
        self.assertLess(body.index(JA_NOTICE), body.index("1 credit: ¥500"))

    def test_credits_page_notice_english(self):
        status, _, body = self.req("GET", "/credits?lang=en",
                                   headers={"Accept": "text/html"})
        self.assertEqual(status, 200)
        self.assertIn(EN_NOTICE, body)

    def test_top_page_pricing_card_notice(self):
        status, _, body = self.req("GET", "/",
                                   headers={"Accept": "text/html"})
        self.assertEqual(status, 200)
        self.assertIn(JA_NOTICE, body)

    def test_purchase_posts_refused_503(self):
        cookie, csrf, pid = self.login_cookie()
        for path, payload in [
                ("/credits/confirm", {"csrf": csrf, "lang": "ja",
                                      "credits": "1"}),
                ("/checkout-test", {"csrf": csrf, "lang": "ja",
                                    "credits": "1",
                                    "agree_purchase": "1",
                                    "agree_immediate": "1"})]:
            status, _, body = self.req(
                "POST", path, urlencode(payload),
                {"Content-Type": "application/x-www-form-urlencoded",
                 "Cookie": cookie})
            self.assertEqual(status, 503, path)
            self.assertIn("まだご利用いただけません", body)
        self.assertEqual(P.balance(self.db, pid), 1)  # welcome credit only

    def test_confirm_page_notice_and_disabled(self):
        cookie, csrf, pid = self.login_cookie()
        session = {"id": pid, "name": "U", "balance": 0}
        body = A.purchase_confirm_page("ja", session, csrf, 1)
        self.assertIn(JA_NOTICE, body)
        self.assertIn("現在は購入できません", body)
        self.assertIn("disabled", body)
        body_en = A.purchase_confirm_page("en", session, csrf, 1)
        self.assertIn(EN_NOTICE, body_en)
        self.assertIn("Purchase unavailable", body_en)


if __name__ == "__main__":
    unittest.main()
