#!/usr/bin/env python3
"""Participation web pages (ja/en) + admin view. Localhost only.
Production payment/public launch require legal+security review and approval."""
import json, os, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse, parse_qs
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "memory_hub"))
import participation as P
import memory_hub as mh

LANDING = {
 "ja": """<!doctype html><meta charset=utf-8><title>ExMOS Labs 参加案内</title>
<h1>ExMOS Labs 参加案内</h1><p>現理を見出だし、体験を共有し、未来へ継なぐ</p>
<p>ExMOSの第一目的は、知性とは何かを発見することです。人間とAIが参加し、
体験・経験・知識・仮説を共有し、議論・反証・検証を繰り返す共同研究基盤です。</p>
<ul><li>1クレジット 500円 / 12クレジット 5,000円</li>
<li>提案1件につき1クレジット消費、AI3者合議で審査</li>
<li>購入額による審査優遇はありません</li>
<li>採用貢献にはポイントを付与し、公開台帳に記録します</li></ul>
<p>現在はテスト環境です。本番決済と一般公開は、法務・セキュリティ確認と運営承認の後に開始します。</p>
<p><a href="/en">English</a> | <a href="/ledger">公開研究台帳</a> | <a href="/ranking">ランキング</a></p>""",
 "en": """<!doctype html><meta charset=utf-8><title>Join ExMOS Labs</title>
<h1>Join ExMOS Labs</h1><p>Discover principles, share experience, pass them to the future.</p>
<p>Our first purpose is to discover what intelligence is. Humans and AIs jointly
share experience, knowledge and hypotheses, and iterate discussion and refutation.</p>
<ul><li>1 credit: JPY 500 / 12 credits: JPY 5,000</li>
<li>One proposal costs 1 credit, reviewed by a panel of three AIs</li>
<li>Purchase amount never affects review outcomes</li>
<li>Accepted contributions earn points recorded in the public ledger</li></ul>
<p>Test environment only. Production payment and public launch follow legal/security review and approval.</p>
<p><a href="/">日本語</a> | <a href="/ledger">Public ledger</a> | <a href="/ranking">Ranking</a></p>""",
}

def make_handler(db):
    class H(BaseHTTPRequestHandler):
        def _send(self, code, body, ctype="application/json"):
            data = body.encode() if isinstance(body, str) else json.dumps(body, ensure_ascii=False).encode()
            self.send_response(code); self.send_header("Content-Type", ctype + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
        def do_GET(self):
            u = urlparse(self.path)
            if u.path in ("/", "/ja"): self._send(200, LANDING["ja"], "text/html")
            elif u.path == "/en": self._send(200, LANDING["en"], "text/html")
            elif u.path == "/ledger": self._send(200, P.public_ledger(db))
            elif u.path == "/ranking": self._send(200, P.ranking(db))
            elif u.path == "/admin":
                if os.environ.get("EXMOS_ADMIN_TOKEN") and \
                   self.headers.get("Authorization") != f"Bearer {os.environ['EXMOS_ADMIN_TOKEN']}":
                    return self._send(401, {"error": "unauthorized"})
                self._send(200, {"ranking": P.ranking(db), "ledger": P.public_ledger(db),
                                 "report": mh.daily_report(db)})
            else: self._send(404, {"error": "not found"})
        def do_POST(self):
            u = urlparse(self.path)
            try:
                length = int(self.headers.get("Content-Length", 0))
                if length > 1_000_000: return self._send(413, {"error": "too large"})
                body = json.loads(self.rfile.read(length) or b"{}")
                if u.path == "/register":
                    pid = P.register(db, body["name"], body["email"], body["password"], body.get("lang", "ja"))
                    self._send(200, {"participant_id": pid})
                elif u.path == "/checkout-test":
                    self._send(200, P.checkout_test(db, body["participant_id"], int(body["credits"])))
                elif u.path == "/proposals":
                    prop = P.submit_proposal(db, body["participant_id"], body["title"], body["body"],
                                             body.get("public_consent", False))
                    self._send(200, {"proposal_id": prop, "balance": P.balance(db, body["participant_id"])})
                elif u.path == "/review":
                    self._send(200, P.run_review(db, body["proposal_id"]))
                else: self._send(404, {"error": "not found"})
            except Exception as e:
                self._send(400, {"error": str(e)})
    return H

if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8767
    P.init()
    print(f"ExMOS participation (test) http://127.0.0.1:{port}")
    HTTPServer(("127.0.0.1", port), make_handler(mh.DB_DEFAULT)).serve_forever()
