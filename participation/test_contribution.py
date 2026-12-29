import os, sys, tempfile, unittest
from datetime import datetime, timezone, timedelta
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import participation as P
import memory_hub as mh

NEW_RESEARCH = ("新しい仮説として、経験の共有が理解を生む独立した問いを提示します。"
                "検証可能な形で、反証条件も明確に述べます。"
                "知性の根本原理に関わる重要な問題提起です。")

class TestContribution(unittest.TestCase):
    def setUp(self):
        self.db = os.path.join(tempfile.mkdtemp(), "t.db"); P.init(self.db)
        self.owner = P.register(self.db, "提案者", "a@example.com", "pw123456")
        self.pid = P.register(self.db, "議論者", "b@example.com", "pw123456")
        P.checkout_test(self.db, self.owner, 12)
        self.prop = P.create_research(self.db, self.owner, "知性とは何か",
                                      problem="知性の定義が曖昧")
        P.checkout_test(self.db, self.pid, 1)

    def test_grant_idempotent_no_auto_thread_then_launch_consumes(self):
        post = P.add_post(self.db, self.pid, self.prop, "hypothesis", NEW_RESEARCH)
        self.assertEqual(P.balance(self.db, self.pid), 1)  # discussion: no charge
        before = len(P.list_research(self.db, "all"))
        result = P.run_review(self.db, self.prop,
                              gemini_transport=lambda p: "判定: 可決\n新規研究: 可決\n反証: 可決\n証拠: 可決")
        adopted = [c for c in result["contributions"]
                   if c["category"] == "new_research" and c["verdict"] == "accepted"]
        self.assertEqual(len(adopted), 1)
        self.assertTrue(adopted[0]["credit_granted"])
        self.assertEqual(P.balance(self.db, self.pid), 2)
        # The 1 credit is for starting the new research; no contribution
        # points at post-adoption time (2026-12-27 decision).
        poster = [r for r in P.ranking(self.db) if r["name"] == "議論者"][0]
        self.assertEqual(poster["points"], 0)
        # Adoption is an evaluation only: no thread auto-created.
        self.assertEqual(len(P.list_research(self.db, "all")), before)
        # Re-review must not grant twice.
        P.run_review(self.db, self.prop, gemini_transport=lambda p: "判定: 可決\n新規研究: 可決\n反証: 可決\n証拠: 可決")
        self.assertEqual(P.balance(self.db, self.pid), 2)
        lots = P.credit_lots(self.db, self.pid)
        self.assertEqual({l["kind"] for l in lots}, {"purchase", "contribution"})
        grant = [l for l in lots if l["kind"] == "contribution"][0]
        self.assertEqual(grant["source_id"], post)
        # Launching actually consumes 1 and keeps the origin link.
        new = P.create_research(self.db, self.pid, "派生研究", problem="問い",
                                origin_proposal_id=self.prop, origin_post_id=post)
        self.assertEqual(P.balance(self.db, self.pid), 1)
        item = P.get_research(self.db, new)
        self.assertEqual((item["origin_proposal_id"], item["origin_post_id"]),
                         (self.prop, post))
        notes = P.list_notifications(self.db, self.pid)
        self.assertTrue(any(n["kind"] == "contribution_credit" for n in notes))
        mine = P.mypage(self.db, self.pid)
        self.assertIn("contribution", mine["balance_by_kind"])
        self.assertTrue(mine["contribution_evaluations"])

    def test_granted_credit_alone_enables_launch(self):
        post = P.add_post(self.db, self.pid, self.prop, "hypothesis", NEW_RESEARCH)
        P.run_review(self.db, self.prop, gemini_transport=lambda p: "判定: 可決\n新規研究: 可決\n反証: 可決\n証拠: 可決")
        # Spend the purchased credit first (earliest expiry), leaving the grant.
        P.create_research(self.db, self.pid, "研究1", problem="x")
        self.assertEqual(P.balance(self.db, self.pid), 1)
        P.create_research(self.db, self.pid, "研究2", problem="y",
                          origin_post_id=post)
        self.assertEqual(P.balance(self.db, self.pid), 0)

    def test_refutation_evidence_points_and_cap(self):
        body = "決定的な反例により仮説は棄却されるべきです。" + "根拠を詳述します。" * 30
        P.add_post(self.db, self.pid, self.prop, "refutation", body,
                   evidence_url="https://example.com/refutation", important=True)
        result = P.run_review(self.db, self.prop,
                              gemini_transport=lambda p: "判定: 可決\n新規研究: 可決\n反証: 可決\n証拠: 可決")
        by_cat = {c["category"]: c for c in result["contributions"]}
        self.assertEqual(by_cat["refutation"]["verdict"], "accepted")
        self.assertTrue(1 <= by_cat["refutation"]["points"] <= 3)
        self.assertEqual(by_cat["evidence"]["verdict"], "accepted")
        self.assertTrue(1 <= by_cat["evidence"]["points"] <= 3)
        self.assertLessEqual(sum(c["points"] for c in result["contributions"]), 6)
        rank = [r for r in P.ranking(self.db) if r["name"] == "議論者"][0]
        self.assertEqual(rank["new_points"], rank["points"])
        self.assertEqual(rank["legacy_points"], 0)
        # History: no legacy 10-point award for the thread owner
        # (retired 2026-12-22). 2026-12-27 decision: the adopted
        # research item awards its creator 10 new-system points.
        owner = [r for r in P.ranking(self.db) if r["name"] == "提案者"][0]
        self.assertEqual(owner["legacy_points"], 0)
        self.assertEqual(owner["new_points"], 10)
        self.assertEqual(owner["points"], 10)
        # Points do not convert to credits.
        self.assertEqual(P.balance(self.db, self.pid), 1)
        ledger = P.public_ledger(self.db)
        self.assertTrue(ledger[0]["contribution_evaluations"])

    def test_lot_expiry_allocation_and_revoke(self):
        con = mh.connect(self.db)
        soon = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
        ledger_id = P.uid()
        con.execute("INSERT INTO credit_ledger VALUES (?,?,?,?,?,?)",
                    (ledger_id, self.pid, 1, "purchase_test", soon, P.now()))
        con.commit(); con.close()
        P.init(self.db)  # backfill lot from ledger
        self.assertEqual(P.balance(self.db, self.pid), 2)
        P.create_research(self.db, self.pid, "期限順消費", problem="x")
        lots = {l["expires_at"][:10]: l for l in P.credit_lots(self.db, self.pid)}
        self.assertEqual(lots[soon[:10]]["remaining"], 0)  # earliest expiry first
        grant = P.grant_contribution_credit(self.db, self.pid, "post-x")
        self.assertTrue(grant["granted"])
        again = P.grant_contribution_credit(self.db, self.pid, "post-x")
        self.assertFalse(again["granted"])  # idempotent
        revoked = P.revoke_credit_lot(self.db, grant["lot_id"], "不正確認のため取消し")
        self.assertEqual(revoked["revoked"], 1)
        lot = [l for l in P.credit_lots(self.db, self.pid)
               if l["id"] == grant["lot_id"]][0]
        self.assertEqual((lot["remaining"], lot["revoke_reason"]),
                         (0, "不正確認のため取消し"))
        with self.assertRaises(ValueError):
            P.revoke_credit_lot(self.db, grant["lot_id"], "再取消し")

    def test_adopted_research_creator_points_idempotent(self):
        # 2026-12-27 decision: adopted new research item -> creator 10
        # points, reflected in ranking; re-review never awards twice.
        result = P.run_review(self.db, self.prop,
                              gemini_transport=lambda p: "判定: 可決\n新規研究: 可決\n反証: 可決\n証拠: 可決")
        self.assertEqual(result["status"], "accepted")
        self.assertTrue(result["adopted_points"]["granted"])
        self.assertEqual(result["adopted_points"]["points"], 10)
        owner = [r for r in P.ranking(self.db) if r["name"] == "提案者"][0]
        self.assertEqual((owner["points"], owner["new_points"],
                          owner["legacy_points"], owner["accepted"]),
                         (10, 10, 0, 1))
        again = P.run_review(self.db, self.prop,
                             gemini_transport=lambda p: "判定: 可決\n新規研究: 可決\n反証: 可決\n証拠: 可決")
        self.assertFalse(again["adopted_points"]["granted"])
        direct = P.grant_research_adopted_points(self.db, self.prop)
        self.assertFalse(direct["granted"])
        owner = [r for r in P.ranking(self.db) if r["name"] == "提案者"][0]
        self.assertEqual(owner["points"], 10)
        notes = P.list_notifications(self.db, self.owner)
        self.assertTrue(any(n["kind"] == "contribution_points"
                            and "10ポイント" in n["message"] for n in notes))
        mine = P.mypage(self.db, self.owner)
        self.assertEqual((mine["points_total"], mine["new_points"]), (10, 10))

    def test_rejected_research_no_creator_points(self):
        prop = P.create_research(self.db, self.owner, "削除する提案",
                                 problem="記録を削除する")
        result = P.run_review(self.db, prop,
                              gemini_transport=lambda p: "判定: 否決")
        self.assertEqual(result["status"], "rejected")
        self.assertFalse(result["adopted_points"]["granted"])
        owner = [r for r in P.ranking(self.db) if r["name"] == "提案者"][0]
        self.assertEqual(owner["points"], 0)

    def test_legacy_award_blocks_double_adopted_points(self):
        con = mh.connect(self.db)
        con.execute("INSERT INTO points_ledger(id,participant_id,proposal_id,points,reason,created_at) VALUES (?,?,?,?,?,?)",
                    (P.uid(), self.owner, self.prop, 10, "accepted", P.now()))
        con.execute("UPDATE proposals SET status='accepted' WHERE id=?",
                    (self.prop,))
        con.commit(); con.close()
        grant = P.grant_research_adopted_points(self.db, self.prop)
        self.assertFalse(grant["granted"])
        owner = [r for r in P.ranking(self.db) if r["name"] == "提案者"][0]
        self.assertEqual((owner["points"], owner["legacy_points"],
                          owner["new_points"]), (10, 10, 0))

    def test_legacy_points_kept_and_split(self):
        con = mh.connect(self.db)
        con.execute("INSERT INTO points_ledger(id,participant_id,proposal_id,points,reason,created_at) VALUES (?,?,?,?,?,?)",
                    (P.uid(), self.pid, self.prop, 10, "accepted", P.now()))
        con.commit(); con.close()
        rank = [r for r in P.ranking(self.db) if r["name"] == "議論者"][0]
        self.assertEqual((rank["legacy_points"], rank["new_points"], rank["points"]),
                         (10, 0, 10))

if __name__ == "__main__":
    unittest.main()
