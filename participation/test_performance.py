import os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import participation as P


class TestPerformanceShape(unittest.TestCase):
    """Query-shape regressions behind the 2026-12-22 speed fix:
    aggregate queries instead of N+1, and a read cache validated by a
    lightweight meta (count/latest-update) check."""
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.db = os.path.join(self.dir, "t.db")
        P.init(self.db)
        self.pid = P.register(self.db, "提案者", "a@example.com", "pw123456")
        P.checkout_test(self.db, self.pid, 12)
        self.prop = P.create_research(self.db, self.pid, "知性とは何か",
                                      idempotency_key="k1")

    def test_list_and_ranking_and_ledger_shapes(self):
        P.add_post(self.db, self.pid, self.prop, "hypothesis", "仮説です")
        items = P.list_research(self.db, "all")
        self.assertEqual(items[0]["post_count"], 1)
        self.assertEqual(items[0]["participant_count"], 1)
        rank = P.ranking(self.db)
        self.assertEqual(rank[0]["participant_id"], self.pid)
        ledger = P.public_ledger(self.db)
        self.assertEqual(len(ledger[0]["posts"]), 1)

    def test_cache_meta_check_reflects_new_post(self):
        os.environ["EXMOS_READ_CACHE"] = "1"
        try:
            P.invalidate_cache()
            before = P.list_research(self.db, "all")[0]["post_count"]
            again = P.list_research(self.db, "all")[0]["post_count"]
            self.assertEqual(before, again)
            P.add_post(self.db, self.pid, self.prop, "evidence", "証拠です")
            P.invalidate_cache()  # app write path invalidates on POST
            after = P.list_research(self.db, "all")[0]["post_count"]
            self.assertEqual(after, before + 1)  # meta check reloads
        finally:
            os.environ.pop("EXMOS_READ_CACHE", None)
            P.invalidate_cache()

    def test_background_refresh_prefetches(self):
        os.environ["EXMOS_READ_CACHE"] = "1"
        try:
            P.invalidate_cache()
            P._refresh_cache_once(self.db)
            self.assertIn((self.db, "research:all"), P._CACHE)
            items = P.list_research(self.db, "all")  # served from cache
            self.assertEqual(len(items), 1)
            P.add_post(self.db, self.pid, self.prop, "evidence", "証拠です")
            P.invalidate_cache()  # write path invalidation
            self.assertEqual(P.list_research(self.db, "all")[0]["post_count"], 1)
        finally:
            os.environ.pop("EXMOS_READ_CACHE", None)
            P.invalidate_cache()

    def test_thread_detail_and_sidebars_cached(self):
        # 2026-12-27: the thread page was the one display path outside
        # the read cache (~10 sequential remote round trips, ~2s).
        os.environ["EXMOS_READ_CACHE"] = "1"
        try:
            P.invalidate_cache()
            item = P.get_research(self.db, self.prop)
            self.assertEqual(item["post_count"], 0)
            self.assertIn((self.db, f"research_detail:{self.prop}"),
                          P._CACHE)
            P.related_research(self.db, self.prop)
            P.related_memories(self.db, self.prop)
            self.assertEqual(P.ledger_count(self.db), 0)
            for key in (f"related:{self.prop}:5",
                        f"related_mem:{self.prop}:10", "ledger_count"):
                self.assertIn((self.db, key), P._CACHE)
            # A write through the app path invalidates, so the next
            # thread view reflects the new post.
            P.add_post(self.db, self.pid, self.prop, "evidence", "証拠です")
            P.invalidate_cache()
            self.assertEqual(
                P.get_research(self.db, self.prop)["post_count"], 1)
            # Private/internal reads bypass the cache entirely.
            P.invalidate_cache()
            P.get_research(self.db, self.prop, include_private=True)
            self.assertNotIn((self.db, f"research_detail:{self.prop}"),
                             P._CACHE)
        finally:
            os.environ.pop("EXMOS_READ_CACHE", None)
            P.invalidate_cache()

    def test_background_refresh_uses_page_cache_keys(self):
        # The prefetched ledger used key "ledger", which never matched
        # public_ledger's parameterised key, so it was never served.
        os.environ["EXMOS_READ_CACHE"] = "1"
        try:
            P.invalidate_cache()
            P._refresh_cache_once(self.db)
            for key in ("research:discussing", "research:all", "ranking",
                        "researcher_counts", "ledger_count",
                        "ledger:None:0:False", "ledger:10:0:True"):
                self.assertIn((self.db, key), P._CACHE)
            self.assertEqual(len(P.public_ledger(self.db)), 1)
        finally:
            os.environ.pop("EXMOS_READ_CACHE", None)
            P.invalidate_cache()

    def test_balance_only_this_participant(self):
        other = P.register(self.db, "他者", "b@example.com", "pw123456")
        self.assertEqual(P.balance(self.db, other), 0)
        self.assertEqual(P.balance(self.db, self.pid), 11)


if __name__ == "__main__":
    unittest.main()
