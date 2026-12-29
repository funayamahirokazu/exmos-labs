"""Withdrawal = personal-record deletion request (Funayama, 2026-12-29).

Terms v1.6 / privacy v1.5: request by email from the registered
address, identity verification, admin deletes account + identifying
records; research posts/review records stay anonymized. No
auto-deletion. My Page shows the guidance (ja/en).
"""
import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import participation as P
import app as A

LEGAL = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                     "..", "docs", "legal")

def read(name):
    with open(os.path.join(LEGAL, name), encoding="utf-8") as f:
        return f.read()

class WithdrawalTest(unittest.TestCase):
    def test_versions(self):
        self.assertEqual(P.LEGAL_VERSIONS["terms"], "1.8")
        self.assertEqual(P.LEGAL_VERSIONS["privacy"], "1.5")

    def test_terms_ja_en(self):
        ja = read("TERMS.md")
        self.assertIn("第1.8版", ja)
        self.assertIn("個人記録の削除要請", ja)
        self.assertIn("funayamahirokazu0326@gmail.com", ja)
        self.assertIn("匿名化したうえで研究台帳等に残します", ja)
        self.assertNotIn("所定の方法で退会", ja)
        en = read("TERMS_EN.md")
        self.assertIn("Version: 1.8", en)
        self.assertIn("Personal record deletion request", en)
        self.assertIn("anonymized", en)
        self.assertNotIn("may withdraw by the prescribed method", en)

    def test_privacy_ja_en(self):
        ja = read("PRIVACY.md")
        self.assertIn("第1.5版", ja)
        self.assertIn("個人記録の削除要請を起点", ja)
        en = read("PRIVACY_EN.md")
        self.assertIn("Version: 1.5", en)
        self.assertIn("deletion of their personal records", en)

    def test_legal_pages_render(self):
        ja = A.legal_page("ja", "terms", None)
        self.assertIn("個人記録の削除要請", ja)
        en = A.legal_page("en", "terms", None)
        self.assertIn("deletion of personal records", en.lower())

if __name__ == "__main__":
    unittest.main()
