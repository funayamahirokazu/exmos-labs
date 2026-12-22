import os, re, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import participation as P
import app as A

class TestCollapsible(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(); self.db = os.path.join(self.dir, "t.db")
        P.init(self.db)
        self.pid = P.register(self.db, "提案者", "a@example.com", "pw123456")
        P.checkout_test(self.db, self.pid, 12)
        self.prop = P.create_research(
            self.db, self.pid, "知性とは何か", problem="知性の定義が曖昧",
            hypothesis="経験の共有で理解が深まる", grounds="Exp-003の証拠共有",
            goal="共有の効果を明らかにする", verification_request="反証してください",
            idempotency_key="fold-1")

    def test_research_cards_collapsed_title_only(self):
        items = P.list_research(self.db, "all")
        html = A.research_cards(items, "ja")
        # Collapsed by default: <details> without the open attribute.
        self.assertIn('<details class="card fold">', html)
        self.assertNotIn("<details open", html)
        self.assertNotIn("open>", html.split("</summary>")[0])
        # Summary shows only the title; details and the thread link are inside.
        summary = re.search(r"<summary>(.*?)</summary>", html, re.S).group(1)
        self.assertEqual(summary.strip(), "知性とは何か")
        body = html.split("</summary>", 1)[1]
        self.assertIn("知性の定義が曖昧", body)
        self.assertIn("提案者", body)
        self.assertIn(f'href="/research/{self.prop}?lang=ja"', body)
        self.assertIn("スレッドを開く", body)

    def test_top_page_hint_and_english(self):
        ja = A.top_page(self.db, "ja", None)
        self.assertIn("題名をタップすると詳細が開きます", ja)
        self.assertIn('<details class="card fold">', ja)
        en = A.top_page(self.db, "en", None)
        self.assertIn("Tap a title to expand its details.", en)
        self.assertIn("Open thread", en)

    def test_posts_collapsed_category_author_only(self):
        post_id = P.add_post(self.db, self.pid, self.prop, "refutation",
                             "反証の本文です。")
        item = P.get_research(self.db, self.prop)
        post = [p for p in item["posts"] if p["id"] == post_id][0]
        html = A.post_html(post, "ja", None, "csrf")
        self.assertIn('<details class="card post fold', html)
        self.assertNotIn("<details open", html)
        summary = re.search(r"<summary>(.*?)</summary>", html, re.S).group(1)
        self.assertIn("提案者", summary)
        self.assertNotIn("反証の本文です", summary)
        self.assertIn("反証の本文です", html.split("</summary>", 1)[1])

    def test_thread_page_posts_folded_and_hash_opens(self):
        P.add_post(self.db, self.pid, self.prop, "evidence", "証拠の本文です。")
        item = P.get_research(self.db, self.prop)
        html = A.thread_page(self.db, "ja", None, "csrf", item, {})
        self.assertIn("card post fold", html)
        # Direct links (#post-<id>) open the collapsed post via inline JS.
        self.assertIn("openHashTarget", html)

if __name__ == "__main__":
    unittest.main()
