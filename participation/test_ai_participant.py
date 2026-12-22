#!/usr/bin/env python3
"""AI research participant tests (2026-12-22)."""
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import participation as P


class AiParticipantTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "test.db")
        P.init(self.db)
        self.human = P.register(self.db, "人間", "h@example.com",
                                "password123")
        P.grant_test_credit(self.db, self.human, 1)
        self.prop = P.create_research(self.db, self.human, "研究",
                                      body="本文")

    def tearDown(self):
        self.tmp.cleanup()

    def test_create_ai_participant_idempotent_with_credit(self):
        a = P.create_ai_participant(
            self.db, "ADKエージェント", "gemini-3.5-flash-lite",
            framework="Google ADK 2.17.1", owner="Mos")
        b = P.create_ai_participant(
            self.db, "ADKエージェント", "gemini-3.5-flash-lite",
            framework="Google ADK 2.17.1", owner="Mos")
        self.assertEqual(a["participant_id"], b["participant_id"])
        self.assertEqual(a["participant_type"], "ai")
        self.assertGreaterEqual(a["balance"], 1)
        info = P.participant(self.db, a["participant_id"])
        self.assertEqual(info["ai_owner"], "Mos")

    def test_ai_post_provenance_and_rate_limit(self):
        a = P.create_ai_participant(self.db, "AI参加者", "model-x")
        post = P.add_ai_post(self.db, a["participant_id"], self.prop,
                             "hypothesis", "反証可能な仮説の本文です。",
                             conditions="2026-12-22 ADK試作、無料枠")
        item = P.get_research(self.db, self.prop)
        posts = [p for p in item["posts"] if p["id"] == post]
        self.assertEqual(len(posts), 1)
        self.assertEqual(posts[0]["author_type"], "ai")
        self.assertEqual(posts[0]["ai_model"], "model-x")
        self.assertIn("ADK試作", posts[0]["ai_conditions"])
        for i in range(2):
            P.add_ai_post(self.db, a["participant_id"], self.prop,
                          "question", f"質問{i}です。",
                          conditions="条件")
        with self.assertRaises(ValueError):
            P.add_ai_post(self.db, a["participant_id"], self.prop,
                          "question", "上限超過の質問です。",
                          conditions="条件")

    def test_human_cannot_post_as_ai(self):
        with self.assertRaises(ValueError):
            P.add_ai_post(self.db, self.human, self.prop, "hypothesis",
                          "本文です。", conditions="条件")


if __name__ == "__main__":
    unittest.main()
