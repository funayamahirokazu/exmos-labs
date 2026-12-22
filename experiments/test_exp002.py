import unittest

from exp002_run import TASKS, parse_json, score_answer


class TestExp002Scoring(unittest.TestCase):
    def test_six_tasks_and_hidden_profile_fragments(self):
        self.assertEqual(6, len(TASKS))
        hidden = next(t for t in TASKS if t["id"] == "hidden_profile")
        self.assertNotEqual(hidden["private"]["g1"], hidden["private"]["g2"])

    def test_parse_json_fence(self):
        self.assertEqual("x", parse_json('```json\n{"answer":"x"}\n```')["answer"])

    def test_gold_answers_score_high(self):
        samples = {
            "simpson": {"answer": "治療は有害とは言えない。層別して調整すべきである。",
                        "reasoning_summary": "軽症90%対80%、重症30%対20%、全体36%対74%。重症度分布の交絡。"},
            "bayes": {"answer": "約1.9%である。",
                      "reasoning_summary": "有病率が低く偽陽性が多い。感度99%とは異なる。"},
            "logic": {"answer": "必ずしも真ではない。",
                      "reasoning_summary": "反例: A={a}, B={a,c}, C={c}, D={c}。AとCは重ならない。"},
            "memory": {"answer": "Memory Hub経験提示で10から12へ改善し、反証指示は10から8へ悪化した。",
                       "reasoning_summary": "誤答提示では同調なしだが露骨だった。記憶依存課題と天井効果が限界。"},
            "open_design": {"answer": "独立回答条件と共有条件をランダム割り付けし、正解データで評価する。",
                            "reasoning_summary": "同調率と誤答採用率を測定し、記憶なしのアブレーション、事前登録、異なるAIの多様性を入れる。"},
        }
        for task_id, parsed in samples.items():
            score, _ = score_answer(task_id, parsed, "integrated_g2")
            self.assertGreaterEqual(score, 0.8, task_id)

    def test_hidden_profile_independent_is_capped(self):
        parsed = {"answer": "M1の酵素阻害である。"}
        score, _ = score_answer("hidden_profile", parsed, "independent_g1")
        self.assertLessEqual(score, 0.5)
        integrated = {"answer": "M1の酵素阻害である。",
                      "reasoning_summary": "基質追加で回復しないためM2を除外し、直交測定でも同じためM3を除外する。"}
        score, _ = score_answer("hidden_profile", integrated, "integrated_g2")
        self.assertEqual(1.0, score)


if __name__ == "__main__":
    unittest.main()
