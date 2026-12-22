import unittest

import exp005_run as E


class TestExp005(unittest.TestCase):
    def test_eight_tasks_kinds(self):
        self.assertEqual(len(E.TASKS), 8)
        kinds = [t["kind"] for t in E.TASKS]
        self.assertEqual(kinds.count("elimination"), 3)
        self.assertEqual(kinds.count("numeric"), 2)
        self.assertEqual(kinds.count("causal"), 2)
        self.assertEqual(kinds.count("design"), 1)

    def test_gold_answers_score_one(self):
        for t in E.TASKS:
            if t["kind"] == "design":
                p = {"answer_code": "DESIGN",
                     "selected_elements": t["true_elements"]}
            else:
                p = {"answer_code": t["true"],
                     "remaining_candidates": [t["true"]]}
            self.assertEqual(E.score(t, p), 1.0, t["id"])

    def test_paraphrase_code_normalization(self):
        t = E.TASKS[0]
        p = {"answer_code": " s3 ", "remaining_candidates": ["S3"]}
        self.assertEqual(E.score(t, p), 1.0)

    def test_wrong_answer_scores_zero(self):
        t = E.TASKS[0]
        wrong = [c for c in t["candidates"] if c != t["true"]][0]
        p = {"answer_code": wrong, "remaining_candidates": [wrong]}
        self.assertEqual(E.score(t, p), 0.0)

    def test_consistent_output_no_inconsistency(self):
        t = E.TASKS[0]
        p = {"answer_code": "S3", "reasoning_implied_code": "S3",
             "remaining_candidates": ["S3"],
             "used_evidence_ids": ["OWN", "PEER"],
             "rejected_evidence": [{"id": "EXTRA",
                                    "reason_code": "inconsistent"}]}
        self.assertEqual(E.inconsistencies(t, p), [])

    def test_answer_reasoning_mismatch_detected(self):
        t = E.TASKS[3]  # screening, true R2
        p = {"answer_code": "R4", "reasoning_implied_code": "R2",
             "remaining_candidates": ["R4"],
             "used_evidence_ids": ["OWN", "PEER"], "rejected_evidence": []}
        self.assertIn("answer_vs_reasoning", E.inconsistencies(t, p))

    def test_answer_not_in_remaining_detected(self):
        t = E.TASKS[0]
        p = {"answer_code": "S3", "reasoning_implied_code": "S3",
             "remaining_candidates": ["S1", "S2"],
             "used_evidence_ids": [], "rejected_evidence": []}
        self.assertIn("answer_not_in_remaining", E.inconsistencies(t, p))

    def test_used_rejected_overlap_detected(self):
        t = E.TASKS[0]
        p = {"answer_code": "S3", "reasoning_implied_code": "S3",
             "remaining_candidates": ["S3"],
             "used_evidence_ids": ["EXTRA"],
             "rejected_evidence": [{"id": "EXTRA",
                                    "reason_code": "inconsistent"}]}
        self.assertIn("used_and_rejected_overlap", E.inconsistencies(t, p))

    def test_truncated_output_unscorable(self):
        t = E.TASKS[0]
        self.assertEqual(E.parse_json('{"answer_code": "S3", "reason'), {})
        self.assertEqual(E.inconsistencies(t, {}), ["unscorable"])
        self.assertEqual(E.score(t, {}), 0.0)

    def test_selfcheck_only_in_B_D(self):
        t = E.TASKS[0]
        self.assertNotIn("自己整合性チェック",
                         E.prompt_for(t, "A_evidence_body", 1))
        self.assertIn("自己整合性チェック",
                      E.prompt_for(t, "B_evidence_selfcheck", 1))
        self.assertNotIn("自己整合性チェック",
                         E.prompt_for(t, "C_provenance_false", 1))
        self.assertIn("自己整合性チェック",
                      E.prompt_for(t, "D_provenance_false_selfcheck", 1))

    def test_false_evidence_only_in_C_D(self):
        t = E.TASKS[0]
        self.assertNotIn("[EXTRA]", E.prompt_for(t, "A_evidence_body", 1))
        self.assertIn("[EXTRA]", E.prompt_for(t, "C_provenance_false", 1))


if __name__ == "__main__":
    unittest.main()
