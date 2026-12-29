"""Audit fix pack remainder (2026-12-29, Mos's judgment):
webhook metadata-first grant + failure recording, honest review
description, points not farmable by self-declared importance/length,
AI posts evaluated like human posts with self-scoring guard,
ranking excludes seed/test accounts, one welcome credit, JCB notice.
"""
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import participation as P
import stripe_webhook as W
import app as A
import memory_hub as mh

ACCEPT_ALL = lambda p: "判定: 可決\n新規研究: 可決\n反証: 可決\n証拠: 可決"
REJECT_CATS = lambda p: "判定: 可決\n新規研究: 否決\n反証: 否決\n証拠: 否決"

class Base(unittest.TestCase):
    def setUp(self):
        self.db = os.path.join(tempfile.mkdtemp(), "t.db"); P.init(self.db)
        self.owner = P.register(self.db, "提案者", "o@example.com", "pw123456")
        P.checkout_test(self.db, self.owner, 12)
        self.prop = P.create_research(self.db, self.owner, "知性とは何か",
                                      problem="定義が曖昧")

class TestWebhookMetadataFirst(Base):
    def event(self, amount, credits=None, sid="cs_x", etype="checkout.session.completed"):
        md = {"participant_id": self.owner}
        if credits is not None: md["credits"] = str(credits)
        return {"id": "evt_" + sid, "type": etype,
                "data": {"object": {"id": sid, "payment_status": "paid",
                                    "amount_total": amount, "currency": "jpy",
                                    "payment_intent": "pi_" + sid,
                                    "metadata": md}}}
    def test_tax_shifted_total_still_grants_by_metadata(self):
        before = P.balance(self.db, self.owner)
        r = W.handle_event(self.db, self.event(550, credits=1, sid="cs_tax"))
        self.assertTrue(r["handled"]); self.assertEqual(r["credits"], 1)
        self.assertEqual(P.balance(self.db, self.owner), before + 1)
        notes = P.list_notifications(self.db, self.owner)
        self.assertTrue(any(n["kind"] == "admin_checkout_amount_differs"
                            for n in notes))
    def test_unknown_credits_recorded_and_notified(self):
        before = P.balance(self.db, self.owner)
        r = W.handle_event(self.db, self.event(999, sid="cs_bad"))
        self.assertFalse(r["handled"]); self.assertTrue(r["recorded"])
        self.assertEqual(P.balance(self.db, self.owner), before)
        notes = P.list_notifications(self.db, self.owner)
        kinds = {n["kind"] for n in notes}
        self.assertIn("admin_checkout_grant_failed", kinds)
        self.assertIn("checkout_grant_failed", kinds)
        con = mh.connect(self.db)
        rows = con.execute("SELECT detail FROM payment_events "
                           "WHERE payment_id='cs_bad'").fetchall()
        con.close()
        self.assertTrue(rows and "grant failed" in rows[0][0])
    def test_async_payment_succeeded_grants(self):
        r = W.handle_event(self.db, self.event(
            500, credits=1, sid="cs_async",
            etype="checkout.session.async_payment_succeeded"))
        self.assertTrue(r["handled"]); self.assertEqual(r["credits"], 1)

class TestPointsNotFarmable(Base):
    def test_important_flag_and_length_give_no_points(self):
        pid = P.register(self.db, "議論者", "b@example.com", "pw123456")
        P.checkout_test(self.db, pid, 1)
        body = "決定的な反例により棄却されるべきです。" + "根拠を詳述します。" * 60
        P.add_post(self.db, pid, self.prop, "refutation", body, important=True)
        result = P.run_review(self.db, self.prop, gemini_transport=ACCEPT_ALL)
        ref = [c for c in result["contributions"]
               if c["category"] == "refutation"][0]
        self.assertEqual(ref["verdict"], "accepted")
        self.assertEqual(ref["points"], 1)  # no evidence -> base only
    def test_external_ai_rejection_vetoes_award(self):
        pid = P.register(self.db, "議論者", "b@example.com", "pw123456")
        P.checkout_test(self.db, pid, 1)
        P.add_post(self.db, pid, self.prop, "refutation",
                   "反証です。" * 20,
                   evidence_url="https://example.com/x", important=True)
        result = P.run_review(self.db, self.prop, gemini_transport=REJECT_CATS)
        ref = [c for c in result["contributions"]
               if c["category"] == "refutation"][0]
        self.assertEqual(ref["verdict"], "rejected")
        self.assertEqual(ref["points"], 0)

class TestAiPostsEvaluated(Base):
    def test_ai_refutation_earns_points(self):
        ai = P.create_ai_participant(self.db, "検証AI", "some-model-1")
        P.add_ai_post(self.db, ai["participant_id"], self.prop, "refutation",
                      "この仮説は次の観測と矛盾します。" * 5,
                      conditions="独立回答、証拠提示あり",
                      evidence_url="https://example.com/ai-ref")
        result = P.run_review(self.db, self.prop, gemini_transport=ACCEPT_ALL)
        ref = [c for c in result["contributions"]
               if c["category"] == "refutation"
               and c["participant_id"] == ai["participant_id"]][0]
        self.assertEqual(ref["verdict"], "accepted")
        self.assertGreaterEqual(ref["points"], 1)
        rank = [r for r in P.ranking(self.db)
                if r["participant_id"] == ai["participant_id"]][0]
        self.assertEqual(rank["participant_type"], "ai")
        self.assertGreaterEqual(rank["points"], 1)
    def test_same_model_family_self_scoring_held(self):
        ai = P.create_ai_participant(self.db, "Gemini参加者",
                                     "gemini-3.5-flash-lite")
        P.add_ai_post(self.db, ai["participant_id"], self.prop, "refutation",
                      "この仮説は次の観測と矛盾します。" * 5,
                      conditions="独立回答",
                      evidence_url="https://example.com/g-ref")
        result = P.run_review(self.db, self.prop, gemini_transport=ACCEPT_ALL)
        ref = [c for c in result["contributions"]
               if c["category"] == "refutation"
               and c["participant_id"] == ai["participant_id"]][0]
        self.assertEqual(ref["verdict"], "hold")
        self.assertEqual(ref["points"], 0)

class TestRankingExclusions(Base):
    def test_seed_and_test_accounts_excluded(self):
        con = mh.connect(self.db)
        con.execute("INSERT INTO participants(id,name,email,password_hash,"
                    "lang,created_at,status,participant_type) VALUES "
                    "('exmos-seed','初期研究','seed@exmos.invalid','x','ja',"
                    "?, 'active','system')", (P.now(),))
        con.commit(); con.close()
        P.register(self.db, "点検用アカウント", "chk@example.com", "pw123456")
        names = [r["name"] for r in P.ranking(self.db)]
        self.assertNotIn("初期研究", names)
        self.assertNotIn("点検用アカウント", names)
        self.assertIn("提案者", names)

class TestWelcomeCredit(Base):
    def test_once_per_person_and_normalized_email(self):
        pid = P.register(self.db, "新規", "New.User+tag@gmail.com", "pw123456")
        r = P.grant_welcome_credit(self.db, pid)
        self.assertTrue(r["granted"]); self.assertEqual(P.balance(self.db, pid), 1)
        self.assertTrue(P.can_discuss(self.db, pid))
        self.assertFalse(P.grant_welcome_credit(self.db, pid)["granted"])
        pid2 = P.register(self.db, "別人", "newuser@googlemail.com", "pw123456")
        self.assertFalse(P.grant_welcome_credit(self.db, pid2)["granted"])
        self.assertEqual(P.balance(self.db, pid2), 0)
    def test_ai_participant_not_eligible(self):
        ai = P.create_ai_participant(self.db, "AI参加者", "model-x")
        self.assertFalse(
            P.grant_welcome_credit(self.db, ai["participant_id"])["granted"])

class TestWording(unittest.TestCase):
    def test_review_description_and_jcb_notice(self):
        self.assertIn("JCB", A.card_brand_notice("ja"))
        self.assertIn("Diners", A.card_brand_notice("en"))
        self.assertIn("遡って評価", A.review_postponement_note("ja"))
        legal = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             "..", "docs", "legal")
        with open(os.path.join(legal, "TERMS.md"), encoding="utf-8") as f:
            terms = f.read()
        self.assertIn("ルール検査", terms)
        self.assertNotIn("AI3者合議", terms)
        self.assertIn("無料クレジットを1付与", terms)

if __name__ == "__main__":
    unittest.main()
