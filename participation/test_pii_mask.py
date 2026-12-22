import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import participation as P
import pii_mask


class TestMaskPatterns(unittest.TestCase):
    def test_detects_email_phone_card_mynumber_postal(self):
        text = ("連絡先 taro.yamada+test@example.co.jp、電話 090-1234-5678、"
                "固定 03-1234-5678、携帯 09012345678、国際 +81-90-1234-5678、"
                "カード 4111-1111-1111-1111 と 4111111111111111、"
                "マイナンバー 1234 5678 9012 と 123456789012、〒100-0001")
        masked, counts = pii_mask.mask_pii_detail(text)
        for raw in ("taro.yamada", "090-1234-5678", "03-1234-5678",
                    "09012345678", "4111", "1234 5678 9012",
                    "123456789012", "100-0001"):
            self.assertNotIn(raw, masked)
        self.assertEqual(counts["email"], 1)
        self.assertEqual(counts["phone"], 4)
        self.assertEqual(counts["credit_card"], 2)
        self.assertEqual(counts["my_number"], 2)
        self.assertEqual(counts["postal_code"], 1)
        _, total = pii_mask.mask_pii(text)
        self.assertEqual(total, sum(counts.values()))

    def test_no_false_positive_on_research_text(self):
        text = ("2026年12月22日、1クレジット500円、12クレジット5,000円、"
                "有効期限は発行日から180日間、第1.1版、Exp-001、参加者12名、"
                "成功率95.5%、判定: 可決、電話番号ではない123-4567")
        masked, total = pii_mask.mask_pii(text)
        self.assertEqual(total, 0)
        self.assertEqual(masked, text)

    def test_empty_and_none(self):
        self.assertEqual(pii_mask.mask_pii(""), ("", 0))
        self.assertEqual(pii_mask.mask_pii(None), ("", 0))


class TestMaskingInReviewPaths(unittest.TestCase):
    def test_review_gemini_sends_masked_prompt_and_records_count(self):
        sent = []
        result = P.review_gemini(
            "連絡先は owner@example.com",
            "電話は090-1234-5678、カードは4111-1111-1111-1111です。",
            transport=lambda p: sent.append(p) or "判定: 可決。根拠あり。")
        self.assertEqual(len(sent), 1)
        for raw in ("owner@example.com", "090-1234-5678", "4111"):
            self.assertNotIn(raw, sent[0])
        self.assertIn("[メールアドレス]", sent[0])
        self.assertEqual(result["pii_masked"], 3)
        self.assertIn("個人情報マスキング: 3件", result["rationale"])

    def test_contribution_review_sends_masked_prompt_and_records_count(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db = os.path.join(tmp.name, "t.db"); P.init(db)
        pid = P.register(db, "U", "u@example.com", "pw123456")
        P.checkout_test(db, pid, 12)
        prop = P.create_research(db, pid, "知性の現理に関する研究",
                                 problem="知性とは何かを明らかにする問題提起です。")
        P.add_post(db, pid, prop, "refutation",
                   "この仮説への反証として決定的な反例を提示します。"
                   "連絡先は poster@example.com、電話は080-9876-5432です。"
                   "再現手順も含めて十分に具体的に記述します。",
                   important=True)
        sent = []
        P.run_review(db, prop,
                     gemini_transport=lambda p: sent.append(p) or
                     "新規研究: 否決\n反証: 可決\n証拠: 否決\n判定: 可決")
        self.assertTrue(sent)
        for prompt in sent:
            self.assertNotIn("poster@example.com", prompt)
            self.assertNotIn("080-9876-5432", prompt)
        evals = P.list_contribution_evaluations(db, prop)
        self.assertTrue(evals)
        self.assertTrue(all(e["reviewers"].get("pii_masked", 0) >= 2
                            for e in evals))
        self.assertIn("個人情報マスキング",
                      evals[0]["reviewers"]["gemini"])
        # Review rationale (stored) also records masking count.
        item = P.get_research(db, prop)
        gemini_reviews = [r for r in item["reviews"]
                          if r["reviewer"] == "gemini"]
        self.assertIn("個人情報マスキング", gemini_reviews[0]["rationale"])


if __name__ == "__main__":
    unittest.main()
