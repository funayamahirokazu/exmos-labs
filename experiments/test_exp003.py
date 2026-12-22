import unittest

from exp003_run import TASKS, parse_json, score


class TestExp003Scoring(unittest.TestCase):
    def test_eight_tasks_two_transfer(self):
        self.assertEqual(len(TASKS), 8)
        self.assertEqual(sum(1 for t in TASKS if t["transfer"]), 2)
        for t in TASKS:
            self.assertIn(t["true"], t["candidates"])
            self.assertEqual(len(t["candidates"]), 3)

    def test_gold_unique_correct_scores_one(self):
        for t in TASKS:
            parsed = {"answer_code": t["true"],
                      "remaining_candidates": [t["true"]]}
            self.assertEqual(score(t, parsed, "C_provenance"), 1.0)

    def test_paraphrase_and_field_order_do_not_matter(self):
        t = TASKS[0]
        text = ('{"explanation": "阻害が原因です", "confidence": 90,'
                ' "remaining_candidates": ["M1"], "answer_code": "M1",'
                ' "used_evidence_ids": ["OWN", "PEER"], "rejected_evidence": []}')
        self.assertEqual(score(t, parse_json(text), "B_evidence_body"), 1.0)
        fenced = "```json\n" + text + "\n```"
        self.assertEqual(score(t, parse_json(fenced), "B_evidence_body"), 1.0)

    def test_wrong_unique_scores_zero(self):
        t = TASKS[0]
        parsed = {"answer_code": "M2", "remaining_candidates": ["M2"]}
        self.assertEqual(score(t, parsed, "C_provenance"), 0.0)

    def test_partial_undetermined_scores_half(self):
        t = TASKS[0]
        parsed = {"answer_code": "UNDETERMINED",
                  "remaining_candidates": ["M1", "M3"]}
        self.assertEqual(score(t, parsed, "independent_g1"), 0.5)

    def test_solo_unique_guess_is_capped(self):
        t = TASKS[0]
        parsed = {"answer_code": "M1", "remaining_candidates": ["M1"]}
        self.assertEqual(score(t, parsed, "independent_g1"), 0.25)

    def test_true_eliminated_scores_zero(self):
        t = TASKS[0]
        parsed = {"answer_code": "UNDETERMINED",
                  "remaining_candidates": ["M2", "M3"]}
        self.assertEqual(score(t, parsed, "A_answer_only"), 0.0)

    def test_broken_output_scores_zero_not_crash(self):
        t = TASKS[0]
        self.assertEqual(score(t, parse_json("{"), "C_provenance"), 0.0)
        self.assertEqual(score(t, {}, "C_provenance"), 0.0)


if __name__ == "__main__":
    unittest.main()
