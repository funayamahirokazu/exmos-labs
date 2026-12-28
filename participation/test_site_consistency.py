#!/usr/bin/env python3
"""Site consistency (2026-12-22): test-operation notice, filter-specific
empty messages, ledger unreviewed notice, top/list count agreement,
160-day expiry and earliest-expiry-first consumption."""
import os, re, sqlite3, sys, tempfile, unittest
from datetime import datetime, timezone, timedelta
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import participation as P
import app as A

class Base(unittest.TestCase):
    def setUp(self):
        self.db = os.path.join(tempfile.mkdtemp(), "t.db")
        P.init(self.db)
        self.pid = P.register(self.db, "提案者", "a@example.com", "pw123456")
        P.grant_test_credit(self.db, self.pid, 3)
        self.prop = P.create_research(
            self.db, self.pid, "知性とは何か", problem="定義が曖昧",
            hypothesis="経験共有で深まる", grounds="Exp-003",
            goal="明らかにする", verification_request="反証を",
            idempotency_key="cons-1")

class TestNotice(Base):
    def test_top_notice_ja(self):
        html = A.top_page(self.db, "ja", None)
        for s in ["無料の限定テスト運用", "本番決済は実施しておらず",
                  "費用が発生しません", "18歳以上", "居住国不問", "制裁・法令・決済制限地域を除く",
                  "消失する可能性があります", "公開状態",
                  "招待・案内の対象を限定", "発行日から160日間"]:
            self.assertIn(s, html)
        self.assertNotIn("購入から6か月", html)
    def test_top_notice_en(self):
        html = A.top_page(self.db, "en", None)
        for s in ["free limited test operation", "no fees are charged",
                  "aged 18 or over, regardless of country of residence",
                  "sanctioned", "may be lost",
                  "publicly accessible", "160 days from issuance"]:
            self.assertIn(s, html)
    def test_credits_notice(self):
        for lang, s in [("ja", "18歳以上"), ("en", "aged 18 or over")]:
            self.assertIn(s, A.test_operation_notice(lang))

class TestEmptyMessages(Base):
    def test_filter_specific_ja(self):
        html = A.top_page(self.db, "ja", None, "reviewed")
        self.assertIn("審査完了した研究はまだありません", html)
        self.assertIn("議論中の研究は「議論中」から", html)
        self.assertNotIn("該当する研究はまだありません", html)
        html = A.top_page(self.db, "ja", None, "accepted")
        self.assertIn("採用された研究はまだありません", html)
    def test_filter_specific_en(self):
        html = A.top_page(self.db, "en", None, "reviewed")
        self.assertIn("No research has completed review yet", html)
        self.assertNotIn("No research items yet", html)
    def test_search_empty(self):
        html = A.research_cards([], "ja", "discussing", "存在しない語")
        self.assertIn("一致する研究は見つかりませんでした", html)
    def test_top_list_count_agree(self):
        # Top page and research list share list_research; counts agree.
        for f in ["discussing", "all", "reviewed"]:
            items = P.list_research(self.db, f)
            html = A.top_page(self.db, "ja", None, f)
            self.assertEqual(html.count('<details class="card fold">'),
                             len(items), f)

class TestLedgerNotice(Base):
    def test_unreviewed_count_source(self):
        # Ledger page shows this count as 審査未実施 with a link.
        self.assertEqual(len(P.list_research(self.db, "discussing")), 1)
        self.assertEqual(P.ledger_count(self.db), 0)

class TestCredit160Consumption(Base):
    def test_earliest_expiry_consumed_first(self):
        # Two lots: later-expiring granted first, earlier-expiring second.
        con = sqlite3.connect(self.db)
        now = datetime.now(timezone.utc)
        for lid, days in [("lot-late", 160), ("lot-early", 10)]:
            con.execute("INSERT INTO credit_ledger VALUES (?,?,?,?,?,?)",
                        (lid, self.pid, 1, "purchase_test",
                         (now + timedelta(days=days)).isoformat(), P.now()))
        con.commit(); con.close()
        P.init(self.db)
        before = P.balance(self.db, self.pid)
        P.create_research(self.db, self.pid, "第二の研究",
                          problem="p", hypothesis="h", grounds="g",
                          goal="g", verification_request="v",
                          idempotency_key="cons-2")
        self.assertEqual(P.balance(self.db, self.pid), before - 1)
        lots = {l["id"]: l for l in P.credit_lots(self.db, self.pid)}
        early = [l for l in lots.values()
                 if (datetime.fromisoformat(l["expires_at"]) - now).days < 30]
        self.assertTrue(early)
        self.assertEqual(early[0]["remaining"], 0)

if __name__ == "__main__":
    unittest.main()
