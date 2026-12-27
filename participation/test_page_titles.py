"""Page <title> must follow the display language.

Known defect recorded 2026-12-24: the credits and ranking page titles
stayed in English ("Credits" / "Ranking") even in Japanese display.
The consent page title had the same defect. Fixed 2026-12-27 in the
daily management cycle; English display must stay unchanged.
"""
import http.client, os, sys, tempfile, threading, unittest
from http.server import ThreadingHTTPServer
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import participation as P
import app as A

HTML = {"Accept": "text/html,application/xhtml+xml"}


class TestPageTitles(unittest.TestCase):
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

    def title(self, path):
        con = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        con.request("GET", path, headers=HTML)
        r = con.getresponse(); body = r.read().decode("utf-8", "replace")
        self.assertEqual(r.status, 200, path)
        return body.split("<title>", 1)[1].split("</title>", 1)[0]

    def test_ranking_title_japanese_and_english(self):
        self.assertEqual(self.title("/ranking?lang=ja"),
                         "貢献ランキング | ExMOS Labs")
        self.assertEqual(self.title("/ranking?lang=en"),
                         "Ranking | ExMOS Labs")

    def test_credits_title_japanese_and_english(self):
        self.assertEqual(self.title("/credits?lang=ja"),
                         "クレジット購入 | ExMOS Labs")
        self.assertEqual(self.title("/credits?lang=en"),
                         "Credits | ExMOS Labs")


if __name__ == "__main__":
    unittest.main()
