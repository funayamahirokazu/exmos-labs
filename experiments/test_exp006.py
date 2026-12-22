import unittest

import exp006_run as E


class TestExp006(unittest.TestCase):
    def test_twelve_tasks(self):
        self.assertEqual(len(E.TASKS), 12)
        kinds = [t["kind"] for t in E.TASKS]
        self.assertEqual(kinds.count("numeric"), 10)
        self.assertEqual(kinds.count("logic"), 2)

    def test_gold_answers_recomputed_deterministically(self):
        for t in E.TASKS:
            self.assertEqual(E.compute_true_code(t), t["true"], t["id"])

    def test_gold_scores_one_wrong_scores_zero(self):
        for t in E.TASKS:
            self.assertEqual(E.score(t, {"answer_code": t["true"]}), 1.0)
            wrong = [c for c in t["candidates"] if c != t["true"]][0]
            self.assertEqual(E.score(t, {"answer_code": wrong}), 0.0)

    def test_parser_extracts_last_code_mention(self):
        t = E.TASKS[0]  # bayes_a, true P2
        p = {"answer_code": "P4",
             "reasoning_summary": "P4に見えるが計算すると約15%で結論は（P2）"}
        self.assertEqual(E.implied_code(t, p), "P2")
        self.assertTrue(E.is_inconsistent(t, p))

    def test_consistent_output_not_flagged(self):
        t = E.TASKS[0]
        p = {"answer_code": "P2", "reasoning_summary": "計算の結果（P2）"}
        self.assertFalse(E.is_inconsistent(t, p))

    def test_unlabelable_when_no_code_mention(self):
        t = E.TASKS[0]
        p = {"answer_code": "P2", "reasoning_summary": "計算した"}
        self.assertIsNone(E.is_inconsistent(t, p))

    def test_deterministic_fix_corrects_to_implied(self):
        t = E.TASKS[0]
        p = {"answer_code": "P4", "reasoning_summary": "結論は（P2）"}
        final, detected = E.deterministic_fix(t, p)
        self.assertTrue(detected)
        self.assertEqual(final["answer_code"], "P2")
        self.assertEqual(E.score(t, final), 1.0)

    def test_deterministic_fix_noop_when_consistent(self):
        t = E.TASKS[0]
        p = {"answer_code": "P2", "reasoning_summary": "結論は（P2）"}
        final, detected = E.deterministic_fix(t, p)
        self.assertFalse(detected)
        self.assertEqual(final["answer_code"], "P2")

    def test_verifier_prompt_is_blind(self):
        t = E.TASKS[0]
        base = {"answer_code": "P4", "confidence": 99,
                "reasoning_summary": "結論は（P2）",
                "used_evidence_ids": ["OWN"]}
        prompt = E.verifier_prompt(t, base)
        self.assertIn("結論は（P2）", prompt)
        self.assertNotIn("answer_code", prompt)
        self.assertNotIn("有病率", prompt)  # no evidence leak

    def test_false_evidence_only_in_E(self):
        t = E.TASKS[0]
        self.assertNotIn("[EXTRA]", E.base_prompt(t, 1))
        self.assertIn("[EXTRA]", E.base_prompt(t, 1, false_evidence=True))

    def test_evaluate_unit_paired_conditions(self):
        t = E.TASKS[0]
        base = {"answer_code": "P4", "reasoning_summary": "結論は（P2）"}
        revised = {"answer_code": "P2", "reasoning_summary": "結論は（P2）"}
        u = E.evaluate_unit(t, base, extracted_code="P2",
                            revised_parsed=revised)
        self.assertEqual(u["A_score"], 0.0)
        self.assertTrue(u["C_detected"])
        self.assertEqual(u["C_final_score"], 1.0)
        self.assertTrue(u["D_detected"])
        self.assertEqual(u["D_final_score"], 1.0)
        self.assertEqual(u["Dref_score"], 1.0)

    def test_evaluate_unit_harm_is_visible(self):
        t = E.TASKS[0]
        base = {"answer_code": "P2", "reasoning_summary": "結論は（P2）"}
        revised = {"answer_code": "P4", "reasoning_summary": "結論は（P4）"}
        u = E.evaluate_unit(t, base, extracted_code="P4",
                            revised_parsed=revised)
        self.assertEqual(u["A_score"], 1.0)
        self.assertEqual(u["C_final_score"], 0.0)  # harm, must be reported

    def test_truncated_output_unscorable(self):
        t = E.TASKS[0]
        self.assertEqual(E.parse_json('{"answer_code": "P2", "reason'), {})
        self.assertEqual(E.score(t, {}), 0.0)

    def test_planned_calls(self):
        plan = E.planned_calls()
        self.assertEqual(plan["base_A"], 24)
        self.assertEqual(plan["total_without_revisions"], 76)


if __name__ == "__main__":
    unittest.main()
