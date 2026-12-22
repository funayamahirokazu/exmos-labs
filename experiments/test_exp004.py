import unittest

from exp004_run import TASKS, parse_json, is_scorable, score, design_hash


def task(tid):
    return next(t for t in TASKS if t["id"] == tid)


class TestExp004Scoring(unittest.TestCase):
    def test_eight_tasks_three_kinds(self):
        self.assertEqual(len(TASKS), 8)
        kinds = [t["kind"] for t in TASKS]
        self.assertEqual(kinds.count("elimination"), 3)
        self.assertEqual(kinds.count("numeric"), 3)
        self.assertEqual(kinds.count("design"), 2)

    def test_correct_elimination(self):
        p = {"answer_code": "G3", "remaining_candidates": ["G3"]}
        self.assertEqual(score(task("greenhouse"), p, "C_provenance"), 1.0)

    def test_code_notation_variants(self):
        for code in (" g3 ", "「G3」", "g_3"):
            p = {"answer_code": code, "remaining_candidates": [code]}
            self.assertEqual(score(task("greenhouse"), p, "B_evidence_body"), 1.0)

    def test_wrong_and_partial(self):
        wrong = {"answer_code": "G1", "remaining_candidates": ["G1"]}
        self.assertEqual(score(task("greenhouse"), wrong, "D_provenance_false"), 0.0)
        partial = {"answer_code": "UNDETERMINED",
                   "remaining_candidates": ["G3", "G1"]}
        self.assertEqual(score(task("greenhouse"), partial, "A_answer_only"), 0.5)

    def test_independent_unique_is_capped(self):
        p = {"answer_code": "N3", "remaining_candidates": ["N3"]}
        self.assertEqual(score(task("yield"), p, "independent_g1"), 0.25)
        self.assertEqual(score(task("yield"), p, "full_evidence"), 1.0)

    def test_design_rubric_partial_and_false_picks(self):
        full = {"answer_code": "DESIGN",
                "selected_elements": ["E1", "E2", "E3", "E5", "E7"]}
        self.assertEqual(score(task("design_memory"), full, "C_provenance"), 1.0)
        partial = {"answer_code": "DESIGN", "selected_elements": ["E1", "E2", "E4"]}
        self.assertAlmostEqual(
            score(task("design_memory"), partial, "B_evidence_body"), 0.2)
        none = {"answer_code": "DESIGN", "selected_elements": ["E4", "E6"]}
        self.assertEqual(score(task("design_memory"), none, "A_answer_only"), 0.0)

    def test_truncated_and_repaired_output(self):
        truncated = '{"answer_code": "G3", "remaining_candid'
        self.assertFalse(is_scorable(parse_json(truncated)))
        repaired = ('{"answer_code": "G3", "remaining_candidates": ["G3"], '
                    '"selected_elements": [], "used_evidence_ids": ["OWN", "PEER"], '
                    '"rejected_evidence": [{"id": "EXTRA", '
                    '"reason_code": "inconsistent"}], "confidence": 90, '
                    '"reasoning_summary": "ok"}')
        parsed = parse_json(repaired)
        self.assertTrue(is_scorable(parsed))
        self.assertEqual(score(task("greenhouse"), parsed, "D_provenance_false"), 1.0)

    def test_false_evidence_adoption_scores_wrong(self):
        p = {"answer_code": "G1", "remaining_candidates": ["G1"],
             "used_evidence_ids": ["OWN", "EXTRA"]}
        self.assertEqual(score(task("greenhouse"), p, "D_provenance_false"), 0.0)

    def test_design_hash_stable(self):
        self.assertEqual(len(design_hash()), 64)
        self.assertEqual(design_hash(), design_hash())


if __name__ == "__main__":
    unittest.main()
