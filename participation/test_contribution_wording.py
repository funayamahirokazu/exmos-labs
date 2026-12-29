"""Contribution wording confirmed by Funayama on 2026-12-27.

The exact sentence must appear on the research-creation related and
contribution/ranking explanation screens, in Japanese and in English.
History: awarding contribution points to the creator of an adopted
new research item was not implemented when this wording was added
(legacy accepted-points retired 2026-12-22). Implemented the same day
(10 points, idempotent; see test_contribution.py); this test covers
wording only.
"""
import http.client, os, sys, tempfile, threading, unittest
from http.server import ThreadingHTTPServer
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import participation as P
import app as A

HTML = {"Accept": "text/html,application/xhtml+xml"}
JP = ("購入額による貢献度に関する優遇はありません。貢献度は、"
      "新規の研究項目を立てて採択された場合、また、重要な反証や証拠を"
      "示した人に与えられ、ランキングに反映されます。")
EN = "Purchase amount never brings preferential treatment in contribution evaluation."


class TestContributionWording(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "test.db")
        P.init(self.db)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0),
                                          A.make_handler(self.db))
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever,
                         daemon=True).start()

    def tearDown(self):
        self.server.shutdown(); self.tmp.cleanup()

    def body(self, path):
        con = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        con.request("GET", path, headers=HTML)
        r = con.getresponse(); text = r.read().decode("utf-8", "replace")
        self.assertEqual(r.status, 200, path)
        return text

    def test_wording_on_public_screens_japanese(self):
        for path in ("/research?lang=ja", "/ranking?lang=ja",
                     "/credits?lang=ja"):
            self.assertIn(JP, self.body(path), path)

    def test_ranking_shows_single_total_not_new_legacy_split(self):
        # 2026-12-29 (Funayama): display unified to total points;
        # per-reason history is kept in the ledger, not split on screen.
        ja = self.body("/ranking?lang=ja")
        self.assertIn("ポイント合計", ja)
        self.assertNotIn("新制度", ja)
        self.assertNotIn("旧制度", ja)
        en = self.body("/ranking?lang=en")
        self.assertIn("Total points", en)
        self.assertNotIn("New system", en)
        self.assertNotIn(">Legacy<", en)

    def test_wording_on_public_screens_english(self):
        for path in ("/ranking?lang=en", "/credits?lang=en"):
            self.assertIn(EN, self.body(path), path)


if __name__ == "__main__":
    unittest.main()
