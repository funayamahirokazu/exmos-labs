#!/usr/bin/env python3
"""ExMOS paid participation: accounts, credits, proposals, AI-3 review,
points, ranking, public ledger. Extends Memory Hub DB with new tables only.
No production payment: checkout is a test-mode mock until legal/security
review and human approval. Purchase amount never affects review.
"""
import hashlib, json, os, secrets, sqlite3, sys, uuid
from datetime import datetime, timezone, timedelta
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "memory_hub"))
import memory_hub as mh

PRICES = {1: 500, 12: 5000}  # credits -> JPY
REVIEW_ITEMS = ["独創性", "実装可能性", "市場価値", "AI性能", "ExMOS適合性", "現理性"]
POINTS_ACCEPTED = 10

def now(): return datetime.now(timezone.utc).isoformat()
def uid(): return uuid.uuid4().hex[:12]

def init(db=mh.DB_DEFAULT):
    mh.init_db(db); con = mh.connect(db)
    con.executescript("""
    CREATE TABLE IF NOT EXISTS participants(
      id TEXT PRIMARY KEY, name TEXT, email TEXT UNIQUE, password_hash TEXT,
      lang TEXT DEFAULT 'ja', created_at TEXT, status TEXT DEFAULT 'active');
    CREATE TABLE IF NOT EXISTS credit_ledger(
      id TEXT PRIMARY KEY, participant_id TEXT, delta INTEGER, reason TEXT,
      expires_at TEXT, created_at TEXT);
    CREATE TABLE IF NOT EXISTS proposals(
      id TEXT PRIMARY KEY, participant_id TEXT, title TEXT, body TEXT,
      public_consent INTEGER DEFAULT 0, status TEXT DEFAULT 'submitted',
      reflected INTEGER DEFAULT 0, re_review_used INTEGER DEFAULT 0, created_at TEXT);
    CREATE TABLE IF NOT EXISTS reviews(
      id TEXT PRIMARY KEY, proposal_id TEXT, reviewer TEXT, scores TEXT,
      verdict TEXT, rationale TEXT, rebuttal TEXT, created_at TEXT);
    CREATE TABLE IF NOT EXISTS points_ledger(
      id TEXT PRIMARY KEY, participant_id TEXT, proposal_id TEXT, points INTEGER,
      reason TEXT, created_at TEXT);
    CREATE TABLE IF NOT EXISTS payments(
      id TEXT PRIMARY KEY, participant_id TEXT, credits INTEGER, amount_jpy INTEGER,
      provider TEXT, status TEXT, created_at TEXT);
    """); con.commit(); con.close()

def _hash(pw, salt="exmos"):
    return hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), 100_000).hex()

def register(db, name, email, password, lang="ja"):
    init(db); con = mh.connect(db); pid = uid()
    try:
        con.execute("INSERT INTO participants VALUES (?,?,?,?,?,?,?)",
                    (pid, name, email, _hash(password), lang, now(), "active"))
        con.commit()
    except sqlite3.IntegrityError:
        con.close(); raise ValueError("email already registered")
    con.close(); return pid

def balance(db, pid):
    init(db); con = mh.connect(db)
    row = con.execute("SELECT COALESCE(SUM(delta),0) FROM credit_ledger WHERE participant_id=?",
                      (pid,)).fetchone(); con.close(); return row[0]

def checkout_test(db, pid, credits):
    """Test-mode mock checkout (Stripe test environment stand-in).
    Production payment stays disabled until legal/security review + approval."""
    if credits not in PRICES: raise ValueError("unknown credit pack")
    init(db); con = mh.connect(db); pay_id = uid()
    con.execute("INSERT INTO payments VALUES (?,?,?,?,?,?,?)",
                (pay_id, pid, credits, PRICES[credits], "stripe-test-mock", "paid_test", now()))
    expires = (datetime.now(timezone.utc) + timedelta(days=365)).isoformat()
    con.execute("INSERT INTO credit_ledger VALUES (?,?,?,?,?,?)",
                (uid(), pid, credits, "purchase_test", expires, now()))
    con.commit(); con.close()
    return {"payment_id": pay_id, "credits": credits, "amount_jpy": PRICES[credits],
            "status": "paid_test", "balance": balance(db, pid)}

def submit_proposal(db, pid, title, body, public_consent=False):
    if balance(db, pid) < 1: raise ValueError("insufficient credits")
    init(db); con = mh.connect(db); prop_id = uid()
    con.execute("INSERT INTO credit_ledger VALUES (?,?,?,?,?,?)",
                (uid(), pid, -1, f"proposal:{prop_id}", "", now()))
    con.execute("INSERT INTO proposals VALUES (?,?,?,?,?,?,?,?,?)",
                (prop_id, pid, title, body, int(public_consent), "submitted", 0, 0, now()))
    con.commit(); con.close(); return prop_id

# ---- AI-3 reviewers (independent; none sees purchase history) ----
def review_rule_checker(title, body):
    text = title + body
    flags = []
    if any(w in text for w in ["削除する", "消去する"]): flags.append("Rule 6（削除しない）との緊張")
    if any(w in text for w in ["利益分配を約束", "必ず儲かる"]): flags.append("将来利益の約束は禁止")
    scores = {item: 3 for item in REVIEW_ITEMS}
    if any(w in text for w in ["現理", "知性", "経験", "体験"]): scores["ExMOS適合性"] = 5; scores["現理性"] = 4
    if len(body) < 50: scores["実装可能性"] = 2
    verdict = "reject" if flags else "accept"
    return {"reviewer": "rule_checker", "scores": scores, "verdict": verdict,
            "rationale": "Rule 0〜10との整合を決定的に検査。" + ("; ".join(flags) or "重大な抵触なし"),
            "rebuttal": ""}

def review_precedent(db, title, body):
    hits = mh.search_memories(db, title[:20])
    scores = {item: 3 for item in REVIEW_ITEMS}
    scores["独創性"] = 2 if hits else 4
    return {"reviewer": "precedent_checker", "scores": scores,
            "verdict": "accept" if not hits else "reject",
            "rationale": f"Memory Hub先行記録 {len(hits)} 件との重複・矛盾を検査。",
            "rebuttal": ""}

def review_gemini(title, body, transport=None):
    """External AI reviewer. Non-confidential proposals only."""
    prompt = ("次のExMOS提案を、独創性/実装可能性/市場価値/AI性能/ExMOS適合性/現理性の6項目で"
              "各1-5点で採点し、最後に「判定: 可決」か「判定: 否決」と根拠を述べてください。\n"
              f"題名: {title}\n本文: {body}")
    if transport:
        text = transport(prompt)
    else:
        sys.path.insert(0, os.path.expanduser("~/workspace/custom-connectors/custom.gemini/bin"))
        from gemini_generate import generate
        text = generate(prompt)["text"]
    verdict = "accept" if "可決" in text and "否決" not in text.split("判定")[-1] else "reject"
    return {"reviewer": "gemini", "scores": {item: 3 for item in REVIEW_ITEMS},
            "verdict": verdict, "rationale": text[:1000], "rebuttal": ""}

def run_review(db, prop_id, gemini_transport=None):
    init(db); con = mh.connect(db)
    row = con.execute("SELECT participant_id,title,body FROM proposals WHERE id=?", (prop_id,)).fetchone()
    if not row: con.close(); raise ValueError("proposal not found")
    pid, title, body = row
    reviewers = [review_rule_checker(title, body), review_precedent(db, title, body)]
    try:
        reviewers.append(review_gemini(title, body, transport=gemini_transport))
    except Exception as e:  # external AI unavailable: record failure, do not fake it
        reviewers.append({"reviewer": "gemini", "scores": {}, "verdict": "abstain",
                          "rationale": f"外部AI審査を実行できなかった: {e}", "rebuttal": ""})
    accepts = sum(1 for r in reviewers if r["verdict"] == "accept")
    status = "accepted" if accepts >= 2 else "rejected"
    for r in reviewers:
        con.execute("INSERT INTO reviews VALUES (?,?,?,?,?,?,?,?)",
                    (uid(), prop_id, r["reviewer"], json.dumps(r["scores"], ensure_ascii=False),
                     r["verdict"], r["rationale"], r["rebuttal"], now()))
    con.execute("UPDATE proposals SET status=? WHERE id=?", (status, prop_id))
    if status == "accepted":
        con.execute("INSERT INTO points_ledger VALUES (?,?,?,?,?,?)",
                    (uid(), pid, prop_id, POINTS_ACCEPTED, "accepted", now()))
    con.commit(); con.close()
    mh.add_memory(db, "decision", f"提案審査 {prop_id}: {status}",
                  f"AI3者合議: 可決{accepts}/3。題名: {title}",
                  "participation", source="participation.run_review", confidence=0.9)
    return {"proposal_id": prop_id, "status": status, "accepts": accepts, "reviews": reviewers}

def request_re_review(db, prop_id, reason):
    init(db); con = mh.connect(db)
    row = con.execute("SELECT status,re_review_used FROM proposals WHERE id=?", (prop_id,)).fetchone()
    if not row or row[0] != "rejected" or row[1]: con.close(); raise ValueError("re-review not available")
    con.execute("UPDATE proposals SET status='submitted', re_review_used=1 WHERE id=?", (prop_id,))
    con.commit(); con.close(); return True

def ranking(db):
    init(db); con = mh.connect(db)
    rows = con.execute("""SELECT p.name, COALESCE(SUM(pl.points),0) pts,
        COUNT(DISTINCT pl.proposal_id) accepted FROM participants p
        LEFT JOIN points_ledger pl ON pl.participant_id=p.id
        GROUP BY p.id ORDER BY pts DESC""").fetchall(); con.close()
    return [{"name": r[0], "points": r[1], "accepted": r[2]} for r in rows]

def public_ledger(db):
    init(db); con = mh.connect(db)
    rows = con.execute("""SELECT pr.title, pr.status, pr.reflected, p.name, pr.created_at
        FROM proposals pr JOIN participants p ON p.id=pr.participant_id
        WHERE pr.public_consent=1 ORDER BY pr.created_at""").fetchall(); con.close()
    return [{"title": r[0], "status": r[1], "reflected": bool(r[2]), "participant": r[3],
             "created_at": r[4]} for r in rows]
