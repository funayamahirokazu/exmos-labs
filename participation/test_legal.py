import http.client, json, os, sys, tempfile, threading, unittest
from http.server import ThreadingHTTPServer
from urllib.parse import urlencode
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import participation as P
import app as A

class LegalBase(unittest.TestCase):
    def setUp(self):
        # Existing purchase-flow tests run with the developer flag on;
        # the default (unavailable) state is covered separately.
        os.environ["EXMOS_PURCHASE_ENABLED"] = "1"
        os.environ["EXMOS_MOCK_CHECKOUT_ENABLED"] = "1"
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "test.db")
        P.init(self.db)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), A.make_handler(self.db))
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
    def tearDown(self):
        os.environ.pop("EXMOS_PURCHASE_ENABLED", None); os.environ.pop("EXMOS_MOCK_CHECKOUT_ENABLED", None)
        self.server.shutdown(); self.tmp.cleanup()
    def req(self, method, path, body=None, headers=None):
        con = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        con.request(method, path, body=body, headers=headers or {})
        r = con.getresponse(); data = r.read().decode("utf-8", "replace")
        return r.status, dict(r.getheaders()), data
    def login_cookie(self, email="u@example.com", agree=True):
        form = {"name": "U", "email": email, "password": "pw123456", "lang": "ja"}
        if agree:
            form["agree_terms"] = "1"; form["confirm_eligibility"] = "1"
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
        for path, needle, doc in [("/terms", "利用規約", "terms"),
                             ("/privacy", "プライバシーポリシー", "privacy"),
                             ("/legal", "特定商取引法に基づく表示", "tokushoho"),
                             ("/credits/terms", "クレジット規約", "credits")]:
            status, _, body = self.req("GET", path, headers={"Accept": "text/html"})
            self.assertEqual(status, 200, path)
            self.assertIn(needle, body)
            self.assertIn(f"第{P.LEGAL_VERSIONS[doc]}版", body)
            self.assertIn("2026年12月22日", body)
        status, _, body = self.req("GET", "/", headers={"Accept": "text/html"})
        for href in ("/terms", "/privacy", "/legal", "/credits/terms"):
            self.assertIn(f'href="{href}?lang=ja"', body)
    def test_english_summary_and_japanese_authoritative(self):
        status, _, body = self.req("GET", "/terms?lang=en",
                                   headers={"Accept": "text/html"})
        self.assertEqual(status, 200)
        # v1.4: full English text when TERMS_EN.md exists, otherwise
        # the English summary + authoritative Japanese fallback.
        self.assertTrue("English summary" in body
                        or "reference translation" in body)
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
            urlencode({"csrf": csrf, "lang": "ja", "agree_terms": "1",
                       "confirm_eligibility": "1"}),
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
        self.assertEqual(P.balance(self.db, pid), 1)  # welcome credit only
        status, _, _ = self.req(
            "POST", "/checkout-test",
            json.dumps({"credits": 1, "csrf": csrf, "agree_purchase": "1",
                        "agree_immediate": "1"}),
            {"Content-Type": "application/json", "Cookie": cookie})
        self.assertEqual(status, 200)
        self.assertEqual(P.balance(self.db, pid), 2)  # welcome + purchased
        contexts = [r[0] for r in __import__("sqlite3").connect(self.db).execute(
            "SELECT context FROM consent_records WHERE participant_id=?", (pid,))]
        self.assertTrue(any(c.startswith("purchase") and
                            "purchase_immediate_consent" in c
                            for c in contexts))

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

class TestVersion11(LegalBase):
    # History: v1.3 clarified contribution points; v1.4 (2026-12-27)
    # is global availability (18+, worldwide excl. sanctioned regions).
    def test_legal_versions_are_1_4(self):
        # v1.5 terms/credits (discussion); v1.6 terms/v1.5 privacy
        # (2026-12-29): withdrawal = personal-record deletion request.
        self.assertEqual(P.LEGAL_VERSIONS,
                         {"terms": "1.7", "privacy": "1.5",
                          "tokushoho": "1.4", "credits": "1.6"})

    def test_user_with_only_1_0_consent_must_reconsent(self):
        import sqlite3
        pid = P.register(self.db, "Old", "v10@example.com", "pw123456")
        con = sqlite3.connect(self.db)
        for doc in P.LEGAL_VERSIONS:
            con.execute("INSERT INTO consent_records VALUES (?,?,?,?,?,?)",
                        (P.uid(), pid, doc, "1.0", "register", P.now()))
        con.commit(); con.close()
        self.assertFalse(P.has_current_consent(self.db, pid))
        token, csrf = P.create_session(self.db, pid)
        cookie = f"exmos_session={token}; exmos_csrf={csrf}"
        for path in ("/mypage", "/credits", "/research/new"):
            status, headers, _ = self.req(
                "GET", path, headers={"Accept": "text/html", "Cookie": cookie})
            self.assertEqual(status, 303, path)
            self.assertIn("/consent", headers["Location"], path)
        status, _, body = self.req("GET", "/consent",
                                   headers={"Accept": "text/html",
                                            "Cookie": cookie})
        self.assertEqual(status, 200)
        self.assertIn("第1.7版", body)
        self.assertIn("confirm_eligibility", body)
        status, _, _ = self.req(
            "POST", "/consent",
            urlencode({"csrf": csrf, "lang": "ja", "agree_terms": "1",
                       "confirm_eligibility": "1"}),
            {"Content-Type": "application/x-www-form-urlencoded",
             "Cookie": cookie})
        self.assertEqual(status, 303)
        self.assertTrue(P.has_current_consent(self.db, pid))
        self.assertEqual(
            P.consent_status(self.db, pid)["terms"]["agreed_version"], "1.7")


class TestEligibility(LegalBase):
    def test_register_without_eligibility_rejected(self):
        status, _, body = self.req(
            "POST", "/register",
            urlencode({"name": "U", "email": "e1@example.com",
                       "password": "pw123456", "lang": "ja",
                       "agree_terms": "1"}),
            {"Content-Type": "application/x-www-form-urlencoded"})
        self.assertEqual(status, 400)
        self.assertIn("eligibility", body)
        with self.assertRaises(ValueError):
            P.authenticate(self.db, "e1@example.com", "pw123456")

    def test_register_records_eligibility_in_consent_context(self):
        cookie, csrf, pid = self.login_cookie("e2@example.com")
        import sqlite3
        contexts = [r[0] for r in sqlite3.connect(self.db).execute(
            "SELECT context FROM consent_records WHERE participant_id=?",
            (pid,))]
        self.assertTrue(any("eligibility:age18+_worldwide_excl_sanctioned" in c
                            for c in contexts))

    def test_register_page_shows_eligibility_checkbox(self):
        status, _, body = self.req("GET", "/register",
                                   headers={"Accept": "text/html"})
        self.assertEqual(status, 200)
        self.assertIn("confirm_eligibility", body)
        self.assertIn("18歳以上", body)
        self.assertIn("居住国不問", body)
        self.assertNotIn("日本国内に居住", body)

    def test_consent_without_eligibility_rejected(self):
        # OAuth first-time users land here without any consent record.
        pid = P.register(self.db, "OAuth", "oauth@example.com", "pw123456")
        token, csrf = P.create_session(self.db, pid)
        cookie = f"exmos_session={token}; exmos_csrf={csrf}"
        status, _, body = self.req(
            "POST", "/consent",
            urlencode({"csrf": csrf, "lang": "ja", "agree_terms": "1"}),
            {"Content-Type": "application/x-www-form-urlencoded",
             "Cookie": cookie})
        self.assertEqual(status, 400)
        self.assertIn("eligibility", body)
        self.assertFalse(P.has_current_consent(self.db, pid))


class TestPurchaseConfirm(LegalBase):
    def test_two_step_purchase_flow(self):
        cookie, csrf, pid = self.login_cookie()
        status, _, body = self.req("GET", "/credits",
                                   headers={"Accept": "text/html",
                                            "Cookie": cookie})
        self.assertEqual(status, 200)
        self.assertIn('action="/credits/confirm"', body)
        # Step 1: selection -> final confirmation screen (no charge yet).
        status, _, body = self.req(
            "POST", "/credits/confirm",
            urlencode({"csrf": csrf, "lang": "ja", "credits": "12"}),
            {"Content-Type": "application/x-www-form-urlencoded",
             "Cookie": cookie})
        self.assertEqual(status, 200)
        for needle in ("購入内容の最終確認", "12 credit", "¥5,000",
                       "決済完了後ただちにクレジットを発行", "支払方法・支払時期",
                       "期限を過ぎたクレジットは失効", "本サービス内でのみ利用できます", "発行日から160日間",
                       "利用者都合による返金は原則受け付けません", "二重決済",
                       "テスト環境のため、決済と一般公開は利用できません。実際の課金は行われません",
                       'action="/checkout-test"', "agree_purchase",
                       "agree_immediate", "撤回権を失う"):
            self.assertIn(needle, body)
        self.assertEqual(P.balance(self.db, pid), 1)  # welcome credit
        # Confirming without consent is rejected.
        status, _, _ = self.req(
            "POST", "/checkout-test",
            urlencode({"csrf": csrf, "lang": "ja", "credits": "12"}),
            {"Content-Type": "application/x-www-form-urlencoded",
             "Cookie": cookie})
        self.assertEqual(status, 400)
        self.assertEqual(P.balance(self.db, pid), 1)  # welcome credit only
        # With consent the existing checkout-test processing runs.
        status, _, _ = self.req(
            "POST", "/checkout-test",
            urlencode({"csrf": csrf, "lang": "ja", "credits": "12",
                       "agree_purchase": "1",
                       "agree_immediate": "1"}),
            {"Content-Type": "application/x-www-form-urlencoded",
             "Cookie": cookie})
        self.assertEqual(status, 303)
        self.assertEqual(P.balance(self.db, pid), 13)  # welcome + 12 purchased

    def test_confirm_rejects_unknown_pack_and_anonymous(self):
        cookie, csrf, pid = self.login_cookie()
        status, _, _ = self.req(
            "POST", "/credits/confirm",
            urlencode({"csrf": csrf, "lang": "ja", "credits": "99"}),
            {"Content-Type": "application/x-www-form-urlencoded",
             "Cookie": cookie})
        self.assertEqual(status, 400)
        status, _, _ = self.req(
            "POST", "/credits/confirm",
            urlencode({"csrf": "x", "lang": "ja", "credits": "1"}),
            {"Content-Type": "application/x-www-form-urlencoded"})
        self.assertEqual(status, 403)


class TestReReview(LegalBase):
    def _rejected_research(self):
        cookie, csrf, pid = self.login_cookie()
        P.checkout_test(self.db, pid, 1)
        prop = P.create_research(self.db, pid, "記録を削除する提案",
                                 problem="記録を削除する仕組みを提案する。")
        P.run_review(self.db, prop,
                     gemini_transport=lambda p: "判定: 否決")
        self.assertEqual(P.get_research(self.db, prop)["status"], "rejected")
        return cookie, csrf, pid, prop

    def test_thread_shows_guidance_and_owner_form(self):
        cookie, csrf, pid, prop = self._rejected_research()
        status, _, body = self.req("GET", f"/research/{prop}",
                                   headers={"Accept": "text/html",
                                            "Cookie": cookie})
        self.assertEqual(status, 200)
        self.assertIn("異議申立て・再審査の申請", body)
        self.assertIn(f'action="/research/{prop}/re-review"', body)
        # Anonymous visitors see guidance but no form.
        status, _, body = self.req("GET", f"/research/{prop}",
                                   headers={"Accept": "text/html"})
        self.assertIn("異議申立て・再審査", body)
        self.assertIn("提案者本人", body)
        self.assertNotIn(f'action="/research/{prop}/re-review"', body)

    def test_owner_only_once_with_reason(self):
        cookie, csrf, pid, prop = self._rejected_research()
        other_cookie, other_csrf, _ = self.login_cookie("other@example.com")
        status, _, _ = self.req(
            "POST", f"/research/{prop}/re-review",
            urlencode({"csrf": other_csrf, "lang": "ja",
                       "reason": "他人の申請"}),
            {"Content-Type": "application/x-www-form-urlencoded",
             "Cookie": other_cookie})
        self.assertEqual(status, 403)
        # Empty reason rejected.
        status, _, _ = self.req(
            "POST", f"/research/{prop}/re-review",
            urlencode({"csrf": csrf, "lang": "ja", "reason": "  "}),
            {"Content-Type": "application/x-www-form-urlencoded",
             "Cookie": cookie})
        self.assertEqual(status, 400)
        # Owner applies once; item returns to awaiting review, reason kept.
        status, headers, _ = self.req(
            "POST", f"/research/{prop}/re-review",
            urlencode({"csrf": csrf, "lang": "ja",
                       "reason": "追加の根拠を提示する"}),
            {"Content-Type": "application/x-www-form-urlencoded",
             "Cookie": cookie})
        self.assertEqual(status, 303)
        item = P.get_research(self.db, prop)
        self.assertEqual(item["status"], "submitted")
        self.assertTrue(item["re_review_used"])
        self.assertEqual(item["re_review_reason"], "追加の根拠を提示する")
        # Rejected again -> second request refused, thread says so.
        P.run_review(self.db, prop,
                     gemini_transport=lambda p: "判定: 否決")
        status, _, _ = self.req(
            "POST", f"/research/{prop}/re-review",
            urlencode({"csrf": csrf, "lang": "ja", "reason": "二度目"}),
            {"Content-Type": "application/x-www-form-urlencoded",
             "Cookie": cookie})
        self.assertEqual(status, 400)
        status, _, body = self.req("GET", f"/research/{prop}",
                                   headers={"Accept": "text/html",
                                            "Cookie": cookie})
        self.assertIn("再審査は申請済みです（再審査は1回まで）", body)


if __name__ == "__main__":
    unittest.main()
