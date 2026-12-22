#!/usr/bin/env python3
"""ExMOS paid participation: accounts, credits, proposals, AI-3 review,
points, ranking, public ledger. Extends Memory Hub DB with new tables only.
No production payment: checkout is a test-mode mock until legal/security
review and human approval. Purchase amount never affects review.
"""
import hashlib, hmac, json, os, secrets, sqlite3, sys, uuid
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
    CREATE TABLE IF NOT EXISTS sessions(
      token_hash TEXT PRIMARY KEY, participant_id TEXT, csrf_hash TEXT,
      expires_at TEXT, created_at TEXT);
    CREATE TABLE IF NOT EXISTS discussion_posts(
      id TEXT PRIMARY KEY, proposal_id TEXT, participant_id TEXT,
      author_type TEXT DEFAULT 'human', author_label TEXT, category TEXT,
      body TEXT, parent_id TEXT, quote_post_id TEXT, evidence_url TEXT,
      attachment_name TEXT, attachment_type TEXT, attachment_size INTEGER,
      attachment_path TEXT, important INTEGER DEFAULT 0,
      created_at TEXT, updated_at TEXT);
    CREATE TABLE IF NOT EXISTS notifications(
      id TEXT PRIMARY KEY, participant_id TEXT, proposal_id TEXT, kind TEXT,
      message TEXT, is_read INTEGER DEFAULT 0, created_at TEXT);
    CREATE TABLE IF NOT EXISTS research_memory_links(
      id TEXT PRIMARY KEY, proposal_id TEXT, memory_id TEXT, kind TEXT, created_at TEXT);
    CREATE TABLE IF NOT EXISTS post_edits(
      id TEXT PRIMARY KEY, post_id TEXT, editor_id TEXT, old_body TEXT,
      new_body TEXT, created_at TEXT);
    """)
    # Additive migrations only; existing rows/data are preserved.
    cols={r[1] for r in con.execute("PRAGMA table_info(proposals)")}
    for col,decl in [("problem","TEXT DEFAULT ''"),("hypothesis","TEXT DEFAULT ''"),
                     ("grounds","TEXT DEFAULT ''"),("goal","TEXT DEFAULT ''"),
                     ("verification_request","TEXT DEFAULT ''"),
                     ("discussion_ends_at","TEXT DEFAULT ''"),
                     ("updated_at","TEXT DEFAULT ''"),
                     ("idempotency_key","TEXT DEFAULT ''"),
                     ("review_reason","TEXT DEFAULT ''"),
                     ("review_started_at","TEXT DEFAULT ''")]:
        if col not in cols:
            con.execute(f"ALTER TABLE proposals ADD COLUMN {col} {decl}")
    con.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_proposals_idempotency "
                "ON proposals(participant_id,idempotency_key) WHERE idempotency_key<>''")
    con.execute("CREATE INDEX IF NOT EXISTS idx_posts_proposal ON discussion_posts(proposal_id,created_at)")
    con.commit(); con.close()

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

def _balance_con(con, pid, at=None):
    """Expiry-aware balance. Consumption is allocated to earliest-expiring
    lots first (FIFO by expiry), so expired remainders do not count."""
    at = at or now()
    rows = con.execute("SELECT delta,expires_at,created_at FROM credit_ledger "
                       "WHERE participant_id=? ORDER BY created_at", (pid,)).fetchall()
    lots = [[r[0], r[1] or "9999-12-31"] for r in rows if r[0] > 0]
    lots.sort(key=lambda x: x[1])
    spent = -sum(r[0] for r in rows if r[0] < 0)
    total = 0
    for amount, expires in lots:
        use = min(amount, spent); spent -= use; amount -= use
        if expires > at:
            total += amount
    return total

def balance(db, pid):
    init(db); con = mh.connect(db)
    value = _balance_con(con, pid); con.close(); return value

def checkout_test(db, pid, credits):
    """Test-mode mock checkout (Stripe test environment stand-in).
    Production payment stays disabled until legal/security review + approval."""
    if credits not in PRICES: raise ValueError("unknown credit pack")
    init(db); con = mh.connect(db); pay_id = uid()
    con.execute("INSERT INTO payments VALUES (?,?,?,?,?,?,?)",
                (pay_id, pid, credits, PRICES[credits], "stripe-test-mock", "paid_test", now()))
    expires = (datetime.now(timezone.utc) + timedelta(days=180)).isoformat()
    con.execute("INSERT INTO credit_ledger VALUES (?,?,?,?,?,?)",
                (uid(), pid, credits, "purchase_test", expires, now()))
    con.commit(); con.close()
    return {"payment_id": pay_id, "credits": credits, "amount_jpy": PRICES[credits],
            "status": "paid_test", "balance": balance(db, pid)}

def create_research(db, pid, title, body="", public_consent=True, problem="",
                    hypothesis="", grounds="", goal="", verification_request="",
                    discussion_ends_at="", idempotency_key=""):
    """Create a public research item for exactly 1 credit, atomically.
    Replaying the same idempotency key returns the original item without
    consuming another credit. Purchase size never affects treatment."""
    title=(title or "").strip()
    if not title: raise ValueError("title required")
    if not body:
        body = "\n\n".join(x for x in [problem, hypothesis, grounds, goal,
                                        verification_request] if x)
    init(db); con = mh.connect(db)
    try:
        con.execute("BEGIN IMMEDIATE")
        if idempotency_key:
            row=con.execute("SELECT id FROM proposals WHERE participant_id=? AND idempotency_key=?",
                            (pid,idempotency_key)).fetchone()
            if row:
                con.commit(); return row[0]
        if _balance_con(con, pid) < 1: raise ValueError("insufficient credits")
        prop_id = uid(); ts=now()
        if not discussion_ends_at:
            discussion_ends_at=(datetime.now(timezone.utc)+timedelta(days=7)).isoformat()
        con.execute("INSERT INTO credit_ledger VALUES (?,?,?,?,?,?)",
                    (uid(), pid, -1, f"proposal:{prop_id}", "", ts))
        con.execute("""INSERT INTO proposals(id,participant_id,title,body,public_consent,
          status,reflected,re_review_used,created_at,problem,hypothesis,grounds,goal,
          verification_request,discussion_ends_at,updated_at,idempotency_key)
          VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
          (prop_id,pid,title,body,int(public_consent),"submitted",0,0,ts,problem,
           hypothesis,grounds,goal,verification_request,discussion_ends_at,ts,
           idempotency_key or ""))
        con.commit()
    except Exception:
        con.rollback(); raise
    finally:
        con.close()
    sync_research_to_memory(db, prop_id, "created")
    return prop_id

def submit_proposal(db, pid, title, body, public_consent=False, idempotency_key=""):
    return create_research(db, pid, title, body=body,
                           public_consent=public_consent,
                           idempotency_key=idempotency_key)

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
    thread = thread_context(db, prop_id)
    full_body = body + "\n\n[スレッド全体の議論・証拠・反証・修正履歴]\n" + thread
    reviewers = [review_rule_checker(title, full_body), review_precedent(db, title, full_body)]
    try:
        reviewers.append(review_gemini(title, full_body, transport=gemini_transport))
    except Exception as e:  # external AI unavailable: record failure, do not fake it
        reviewers.append({"reviewer": "gemini", "scores": {}, "verdict": "abstain",
                          "rationale": f"外部AI審査を実行できなかった: {e}", "rebuttal": ""})
    accepts = sum(1 for r in reviewers if r["verdict"] == "accept")
    abstains = sum(1 for r in reviewers if r["verdict"] == "abstain")
    if accepts >= 2: status = "accepted"
    elif accepts == 1 and abstains: status = "hold"
    else: status = "rejected"
    reason = {"accepted":"AI3者合議で2者以上が可決",
              "hold":"可決1者かつ棄権があり、追加証拠・議論を待って保留",
              "rejected":"AI3者合議で可決が過半数に達しなかった"}[status]
    for r in reviewers:
        con.execute("INSERT INTO reviews VALUES (?,?,?,?,?,?,?,?)",
                    (uid(), prop_id, r["reviewer"], json.dumps(r["scores"], ensure_ascii=False),
                     r["verdict"], r["rationale"], r["rebuttal"], now()))
    con.execute("UPDATE proposals SET status=?,review_reason=?,review_started_at=?,updated_at=? WHERE id=?",
                (status, reason, now(), now(), prop_id))
    if status == "accepted":
        con.execute("INSERT INTO points_ledger VALUES (?,?,?,?,?,?)",
                    (uid(), pid, prop_id, POINTS_ACCEPTED, "accepted", now()))
    con.commit(); con.close()
    mh.add_memory(db, "decision", f"提案審査 {prop_id}: {status}",
                  f"AI3者合議: 可決{accepts}/3。題名: {title}",
                  "participation", source="participation.run_review", confidence=0.9)
    sync_research_to_memory(db, prop_id, "review")
    return {"proposal_id": prop_id, "status": status, "accepts": accepts,
            "reason": reason, "reviews": reviewers}

def request_re_review(db, prop_id, reason):
    init(db); con = mh.connect(db)
    row = con.execute("SELECT status,re_review_used FROM proposals WHERE id=?", (prop_id,)).fetchone()
    if not row or row[0] not in ("rejected","hold") or row[1]: con.close(); raise ValueError("re-review not available")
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
    rows = con.execute("""SELECT pr.id,pr.title,pr.body,pr.status,pr.reflected,p.name,
        pr.created_at,pr.problem,pr.hypothesis,pr.grounds,pr.goal,pr.verification_request
        FROM proposals pr JOIN participants p ON p.id=pr.participant_id
        WHERE pr.public_consent=1 ORDER BY pr.created_at""").fetchall()
    out=[]
    for r in rows:
        reviews=[{"reviewer":x[0],"scores":json.loads(x[1] or "{}"),"verdict":x[2],
                  "rationale":x[3],"created_at":x[4],"author_type":"ai"}
                 for x in con.execute("SELECT reviewer,scores,verdict,rationale,created_at "
                                      "FROM reviews WHERE proposal_id=? ORDER BY created_at",(r[0],))]
        posts=list_posts(db,r[0],con=con)
        out.append({"id":r[0],"title":r[1],"body":r[2],"status":r[3],
                    "reflected":bool(r[4]),"participant":r[5],"created_at":r[6],
                    "problem":r[7],"hypothesis":r[8],"grounds":r[9],"goal":r[10],
                    "verification_request":r[11],"reviews":reviews,"posts":posts,
                    "important_posts":[x for x in posts if x["important"] or
                                       x["category"] in ("refutation","evidence")]})
    con.close(); return out

# ---- Research platform: sessions, listing, discussion ----
POST_CATEGORIES = {
    "hypothesis": "仮説・提案", "refutation": "反証・反例",
    "evidence": "証拠・資料", "improvement": "改善案", "question": "質問・検討",
}

def authenticate(db, email, password):
    init(db); con=mh.connect(db)
    row=con.execute("SELECT id,password_hash FROM participants WHERE email=? AND status='active'",
                    ((email or "").strip(),)).fetchone(); con.close()
    if not row or not hmac.compare_digest(row[1], _hash(password or "")):
        raise ValueError("invalid email or password")
    return row[0]

def _token_hash(token): return hashlib.sha256(token.encode()).hexdigest()

def create_session(db, pid, days=30):
    init(db); token=secrets.token_urlsafe(32); csrf=secrets.token_urlsafe(32)
    expires=(datetime.now(timezone.utc)+timedelta(days=days)).isoformat()
    con=mh.connect(db)
    con.execute("INSERT INTO sessions VALUES (?,?,?,?,?)",
                (_token_hash(token),pid,_token_hash(csrf),expires,now()))
    con.commit(); con.close(); return token, csrf

def session_participant(db, token):
    if not token: return None
    init(db); con=mh.connect(db)
    row=con.execute("""SELECT p.id,p.name,p.email,p.lang,s.csrf_hash FROM sessions s
      JOIN participants p ON p.id=s.participant_id
      WHERE s.token_hash=? AND s.expires_at>? AND p.status='active'""",
      (_token_hash(token),now())).fetchone(); con.close()
    if not row: return None
    return {"id":row[0],"name":row[1],"email":row[2],"lang":row[3],
            "csrf_hash":row[4],"balance":balance(db,row[0])}

def verify_csrf(session, csrf):
    return bool(session and csrf and hmac.compare_digest(session["csrf_hash"],_token_hash(csrf)))

def delete_session(db, token):
    if not token: return
    init(db); con=mh.connect(db)
    con.execute("DELETE FROM sessions WHERE token_hash=?",(_token_hash(token),))
    con.commit(); con.close()

def participant(db, pid):
    init(db); con=mh.connect(db)
    row=con.execute("SELECT id,name,email,lang FROM participants WHERE id=?",(pid,)).fetchone()
    con.close()
    return None if not row else {"id":row[0],"name":row[1],"email":row[2],"lang":row[3],
                                 "balance":balance(db,pid)}

def _research_dict(con,r):
    post_count,participants,last=con.execute(
      "SELECT COUNT(*),COUNT(DISTINCT participant_id),MAX(created_at) FROM discussion_posts WHERE proposal_id=?",
      (r[0],)).fetchone()
    return {"id":r[0],"participant_id":r[1],"title":r[2],"body":r[3],
      "public_consent":bool(r[4]),"status":r[5],"reflected":bool(r[6]),
      "created_at":r[7],"problem":r[8] or "","hypothesis":r[9] or "",
      "grounds":r[10] or "","goal":r[11] or "","verification_request":r[12] or "",
      "discussion_ends_at":r[13] or "","updated_at":r[14] or r[7],
      "participant":r[15],"review_reason":(r[16] if len(r)>16 else "") or "","post_count":post_count or 0,
      "participant_count":participants or 0,"last_activity":last or r[14] or r[7]}

_RESEARCH_SELECT="""SELECT pr.id,pr.participant_id,pr.title,pr.body,pr.public_consent,
 pr.status,pr.reflected,pr.created_at,pr.problem,pr.hypothesis,pr.grounds,pr.goal,
 pr.verification_request,pr.discussion_ends_at,pr.updated_at,p.name,pr.review_reason
 FROM proposals pr JOIN participants p ON p.id=pr.participant_id"""

def list_research(db, filter_name="discussing"):
    init(db); con=mh.connect(db)
    rows=con.execute(_RESEARCH_SELECT+" WHERE pr.public_consent=1").fetchall()
    items=[_research_dict(con,r) for r in rows]; con.close()
    f=filter_name or "discussing"
    if f=="discussing": items=[x for x in items if x["status"]=="submitted"]
    elif f=="review_waiting": items=[x for x in items if x["status"]=="submitted"]
    elif f=="reviewed": items=[x for x in items if x["status"] in ("accepted","rejected","hold")]
    elif f=="accepted": items=[x for x in items if x["status"]=="accepted"]
    elif f=="held": items=[x for x in items if x["status"] in ("held","hold")]
    if f=="active":
        items.sort(key=lambda x:(x["post_count"],x["last_activity"]),reverse=True)
    elif f=="new":
        items.sort(key=lambda x:x["created_at"],reverse=True)
    else:
        items.sort(key=lambda x:x["last_activity"],reverse=True)
    return items

def get_research(db, prop_id, include_private=False):
    init(db); con=mh.connect(db)
    row=con.execute(_RESEARCH_SELECT+" WHERE pr.id=?"+("" if include_private else " AND pr.public_consent=1"),
                    (prop_id,)).fetchone()
    if not row: con.close(); return None
    item=_research_dict(con,row)
    item["reviews"]=[{"reviewer":x[0],"scores":json.loads(x[1] or "{}"),"verdict":x[2],
                      "rationale":x[3],"created_at":x[4],"author_type":"ai"}
                     for x in con.execute("SELECT reviewer,scores,verdict,rationale,created_at "
                                          "FROM reviews WHERE proposal_id=? ORDER BY created_at",(prop_id,))]
    item["posts"]=list_posts(db,prop_id,con=con); con.close(); return item

def list_posts(db, prop_id, con=None):
    own=con is None
    if own: init(db); con=mh.connect(db)
    rows=con.execute("""SELECT d.id,d.proposal_id,d.participant_id,d.author_type,
      COALESCE(p.name,d.author_label,''),d.category,d.body,d.parent_id,d.quote_post_id,
      d.evidence_url,d.attachment_name,d.attachment_type,d.attachment_size,
      d.attachment_path,d.important,d.created_at,d.updated_at
      FROM discussion_posts d LEFT JOIN participants p ON p.id=d.participant_id
      WHERE d.proposal_id=? ORDER BY d.created_at,d.id""",(prop_id,)).fetchall()
    posts=[]
    for r in rows:
        edits=[{"editor_id":e[0],"old_body":e[1],"new_body":e[2],"created_at":e[3]}
               for e in con.execute("SELECT editor_id,old_body,new_body,created_at FROM post_edits "
                                    "WHERE post_id=? ORDER BY created_at",(r[0],))]
        posts.append({"id":r[0],"proposal_id":r[1],"participant_id":r[2],
          "author_type":r[3],"author":r[4],"category":r[5],
          "category_label":POST_CATEGORIES.get(r[5],r[5]),"body":r[6],
          "parent_id":r[7] or "","quote_post_id":r[8] or "","evidence_url":r[9] or "",
          "attachment_name":r[10] or "","attachment_type":r[11] or "",
          "attachment_size":r[12] or 0,"attachment_path":r[13] or "",
          "important":bool(r[14]),"created_at":r[15],"updated_at":r[16],"edits":edits})
    if own: con.close()
    return posts

def add_post(db, pid, prop_id, category, body, parent_id="", quote_post_id="",
             evidence_url="", attachment=None, important=False):
    """Discussion post. Requires balance>=1 but never consumes credit."""
    if category not in POST_CATEGORIES: raise ValueError("unknown category")
    body=(body or "").strip()
    if not body: raise ValueError("body required")
    if evidence_url and not evidence_url.startswith(("https://","http://")):
        raise ValueError("evidence_url must be http(s)")
    init(db); con=mh.connect(db)
    try:
        con.execute("BEGIN IMMEDIATE")
        row=con.execute("SELECT public_consent FROM proposals WHERE id=?",(prop_id,)).fetchone()
        if not row or not row[0]: raise ValueError("research not found")
        if _balance_con(con,pid)<1: raise ValueError("credit balance required to discuss")
        for ref in (parent_id,quote_post_id):
            if ref and not con.execute("SELECT 1 FROM discussion_posts WHERE id=? AND proposal_id=?",
                                       (ref,prop_id)).fetchone():
                raise ValueError("referenced post not found")
        hour_ago=(datetime.now(timezone.utc)-timedelta(hours=1)).isoformat()
        recent=con.execute("SELECT COUNT(*) FROM discussion_posts WHERE participant_id=? AND created_at>?",
                           (pid,hour_ago)).fetchone()[0]
        if recent>=10: raise ValueError("rate limit: too many posts in one hour")
        ten_min=(datetime.now(timezone.utc)-timedelta(minutes=10)).isoformat()
        if con.execute("SELECT 1 FROM discussion_posts WHERE participant_id=? AND proposal_id=? AND body=? AND created_at>?",
                       (pid,prop_id,body,ten_min)).fetchone():
            raise ValueError("duplicate post")
        att=attachment or {}; post_id=uid(); ts=now()
        con.execute("""INSERT INTO discussion_posts(id,proposal_id,participant_id,author_type,
          author_label,category,body,parent_id,quote_post_id,evidence_url,attachment_name,
          attachment_type,attachment_size,attachment_path,important,created_at,updated_at)
          VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
          (post_id,prop_id,pid,"human","",category,body,parent_id or "",quote_post_id or "",
           evidence_url or "",att.get("name",""),att.get("type",""),att.get("size",0),
           att.get("path",""),int(bool(important)),ts,ts))
        con.execute("UPDATE proposals SET updated_at=? WHERE id=?",(ts,prop_id))
        con.commit()
    except Exception:
        con.rollback(); raise
    finally: con.close()
    sync_research_to_memory(db, prop_id, "discussion")
    return post_id
    # unreachable legacy path kept out of execution
    if False:
        con.commit(); return post_id

def edit_post(db, pid, post_id, new_body):
    new_body=(new_body or "").strip()
    if not new_body: raise ValueError("body required")
    init(db); con=mh.connect(db)
    try:
        con.execute("BEGIN IMMEDIATE")
        row=con.execute("SELECT participant_id,body,proposal_id FROM discussion_posts WHERE id=?",
                        (post_id,)).fetchone()
        if not row: raise ValueError("post not found")
        if row[0]!=pid: raise ValueError("only the author can edit")
        ts=now()
        con.execute("INSERT INTO post_edits VALUES (?,?,?,?,?,?)",
                    (uid(),post_id,pid,row[1],new_body,ts))
        con.execute("UPDATE discussion_posts SET body=?,updated_at=? WHERE id=?",(new_body,ts,post_id))
        con.execute("UPDATE proposals SET updated_at=? WHERE id=?",(ts,row[2]))
        con.commit(); return True
    except Exception:
        con.rollback(); raise
    finally: con.close()


# ---- Lifecycle, notifications, mypage, search, Memory Hub linkage ----
def _parse_dt(value):
    try: return datetime.fromisoformat((value or "").replace("Z","+00:00"))
    except Exception: return None

def thread_context(db, prop_id):
    item=get_research(db,prop_id,include_private=True)
    if not item: return ""
    lines=[f"問題提起: {item['problem']}",f"仮説: {item['hypothesis']}",
           f"根拠: {item['grounds']}",f"明らかにしたいこと: {item['goal']}",
           f"検証依頼: {item['verification_request']}"]
    for post in item["posts"]:
        lines.append(f"[{post['category_label']}] {post['author']} ({post['author_type']}): {post['body']}"
                     + (f" 証拠URL:{post['evidence_url']}" if post['evidence_url'] else ""))
        for e in post["edits"]:
            lines.append(f"  編集履歴: {e['old_body']} -> {e['new_body']}")
    for r in item["reviews"]:
        lines.append(f"[AI審査:{r['reviewer']}] {r['verdict']}: {r['rationale']}")
    return "\n".join(x for x in lines if x.strip())

def sync_research_to_memory(db, prop_id, kind="snapshot"):
    """Snapshot research into Memory Hub and link successive snapshots.
    Existing memories are never overwritten or deleted."""
    item=get_research(db,prop_id,include_private=True)
    if not item: return None
    body=thread_context(db,prop_id)
    mid=mh.add_memory(db,"report" if kind=="review" else "knowledge",
        f"研究項目 {item['title']} ({kind})", body or item["body"],
        "participation", source=f"participation:{prop_id}",
        evidence=json.dumps({"proposal_id":prop_id,"status":item["status"],
                             "posts":len(item["posts"])},ensure_ascii=False),
        tags=["research",prop_id,item["status"]], confidence=0.8)
    init(db); con=mh.connect(db)
    prev=con.execute("SELECT memory_id FROM research_memory_links WHERE proposal_id=? ORDER BY created_at DESC",
                     (prop_id,)).fetchone()
    con.execute("INSERT INTO research_memory_links VALUES (?,?,?,?,?)",
                (uid(),prop_id,mid,kind,now())); con.commit(); con.close()
    if prev:
        try: mh.link_memories(db,mid,prev[0],"extends")
        except Exception: pass
    return mid

def related_memories(db, prop_id, limit=10):
    init(db); con=mh.connect(db)
    linked=[r[0] for r in con.execute(
        "SELECT memory_id FROM research_memory_links WHERE proposal_id=? ORDER BY created_at DESC",(prop_id,))]
    con.close()
    item=get_research(db,prop_id,include_private=True)
    found=mh.search_memories(db,(item["title"][:20] if item else ""),limit=limit)
    seen=set(); out=[]
    for m in found:
        if m["id"] not in seen:
            seen.add(m["id"]); out.append(m)
    return {"linked_memory_ids":linked,"memories":out[:limit]}

def related_research(db, prop_id, limit=5):
    item=get_research(db,prop_id,include_private=True)
    if not item: return []
    words={w for w in (item["title"]+" "+item["problem"]).replace("、"," ").split() if len(w)>=2}
    scored=[]
    for other in list_research(db,"all"):
        if other["id"]==prop_id: continue
        text=other["title"]+" "+other["problem"]+" "+other["body"]
        score=sum(1 for w in words if w in text)
        scored.append((score,other))
    scored.sort(key=lambda x:(x[0],x[1]["last_activity"]),reverse=True)
    return [x[1] for x in scored[:limit]]

def search_research(db, query):
    q=(query or "").strip().lower()
    items=list_research(db,"all")
    if not q: return items
    return [x for x in items if q in (x["title"]+" "+x["body"]+" "+x["problem"]+" "+
            x["hypothesis"]+" "+x["participant"]).lower()]

def notify(db, pid, prop_id, kind, message):
    init(db); con=mh.connect(db); nid=uid()
    con.execute("INSERT INTO notifications VALUES (?,?,?,?,?,?,?)",
                (nid,pid,prop_id,kind,message,0,now())); con.commit(); con.close()
    return nid

def list_notifications(db, pid):
    init(db); con=mh.connect(db)
    rows=con.execute("SELECT id,proposal_id,kind,message,is_read,created_at FROM notifications "
                     "WHERE participant_id=? ORDER BY created_at DESC",(pid,)).fetchall(); con.close()
    return [{"id":r[0],"proposal_id":r[1],"kind":r[2],"message":r[3],
             "is_read":bool(r[4]),"created_at":r[5]} for r in rows]

def mark_notifications_read(db, pid):
    init(db); con=mh.connect(db)
    con.execute("UPDATE notifications SET is_read=1 WHERE participant_id=?",(pid,))
    con.commit(); con.close()

def evaluate_lifecycle(db, prop_id, at=None):
    """7-day standard discussion; idle 72h => review candidate; active at
    day 7 => extend; day 14 => review. Activity values new evidence,
    refutation, hypothesis improvement etc., not post count alone."""
    item=get_research(db,prop_id,include_private=True)
    if not item: raise ValueError("research not found")
    at_dt=_parse_dt(at) if at else datetime.now(timezone.utc)
    created=_parse_dt(item["created_at"]) or at_dt
    age_days=(at_dt-created).total_seconds()/86400
    last=_parse_dt(item["last_activity"]) or created
    idle_hours=(at_dt-last).total_seconds()/3600
    valuable=0; authors=set()
    for post in item["posts"]:
        ts=_parse_dt(post["created_at"])
        if ts and (at_dt-ts).total_seconds()<=72*3600:
            authors.add(post["participant_id"])
            if post["category"] in ("evidence","refutation","improvement","hypothesis") and \
               (post["evidence_url"] or post["important"] or len(post["body"])>=80):
                valuable+=1
    active = valuable>=1 and len(authors)>=1
    if item["status"]!="submitted": state="reviewed_or_held"
    elif age_days>=14: state="review_due"
    elif age_days>=7 and active: state="extend"
    elif age_days>=7: state="review_due"
    elif idle_hours>=72 and age_days>=3: state="review_candidate"
    else: state="discussing"
    return {"proposal_id":prop_id,"state":state,"age_days":round(age_days,3),
            "idle_hours":round(idle_hours,2),"valuable_recent_posts":valuable,
            "recent_authors":len(authors),"active":active,
            "discussion_ends_at":item["discussion_ends_at"]}

def extend_discussion(db, prop_id, days=7):
    item=get_research(db,prop_id,include_private=True)
    if not item: raise ValueError("research not found")
    base=_parse_dt(item["discussion_ends_at"]) or datetime.now(timezone.utc)
    new_end=(max(base,datetime.now(timezone.utc))+timedelta(days=days)).isoformat()
    init(db); con=mh.connect(db)
    con.execute("UPDATE proposals SET discussion_ends_at=?,updated_at=? WHERE id=?",
                (new_end,now(),prop_id)); con.commit(); con.close()
    return new_end

def reopen_research(db, prop_id):
    init(db); con=mh.connect(db)
    ends=(datetime.now(timezone.utc)+timedelta(days=7)).isoformat()
    cur=con.execute("UPDATE proposals SET status='submitted',discussion_ends_at=?,updated_at=? WHERE id=?",
                    (ends,now(),prop_id)); con.commit(); con.close()
    if not cur.rowcount: raise ValueError("research not found")
    return ends

def set_hold(db, prop_id, reason="管理者判断により保留"):
    init(db); con=mh.connect(db)
    cur=con.execute("UPDATE proposals SET status='hold',review_reason=?,updated_at=? WHERE id=?",
                    (reason,now(),prop_id)); con.commit(); con.close()
    if not cur.rowcount: raise ValueError("research not found")
    return True

def start_review(db, prop_id, gemini_transport=None, force=False, at=None):
    life=evaluate_lifecycle(db,prop_id,at=at)
    if not force and life["state"] not in ("review_due","review_candidate"):
        if life["state"]=="extend":
            extend_discussion(db,prop_id)
            return {"started":False,"reason":"active discussion extended","lifecycle":life}
        return {"started":False,"reason":"discussion period not finished","lifecycle":life}
    item=get_research(db,prop_id,include_private=True)
    recipients={item["participant_id"]} | {p["participant_id"] for p in item["posts"] if p["participant_id"]}
    for pid in recipients:
        notify(db,pid,prop_id,"review_start",
               f"研究「{item['title']}」のAI3者合議審査を開始します。")
    result=run_review(db,prop_id,gemini_transport=gemini_transport)
    result["started"]=True; result["lifecycle"]=life; result["notified"]=len(recipients)
    return result

def mypage(db, pid):
    me=participant(db,pid)
    if not me: raise ValueError("participant not found")
    init(db); con=mh.connect(db)
    payments=[{"id":r[0],"credits":r[1],"amount_jpy":r[2],"provider":r[3],
               "status":r[4],"created_at":r[5]} for r in con.execute(
        "SELECT id,credits,amount_jpy,provider,status,created_at FROM payments "
        "WHERE participant_id=? ORDER BY created_at DESC",(pid,))]
    ledger=[{"delta":r[0],"reason":r[1],"expires_at":r[2],"created_at":r[3]}
            for r in con.execute("SELECT delta,reason,expires_at,created_at FROM credit_ledger "
                                 "WHERE participant_id=? ORDER BY created_at DESC",(pid,))]
    points=[{"proposal_id":r[0],"points":r[1],"reason":r[2],"created_at":r[3]}
            for r in con.execute("SELECT proposal_id,points,reason,created_at FROM points_ledger "
                                 "WHERE participant_id=? ORDER BY created_at DESC",(pid,))]
    con.close()
    mine=[x for x in list_research(db,"all") if x["participant_id"]==pid]
    # include own non-public proposals too
    init(db); con=mh.connect(db)
    rows=con.execute(_RESEARCH_SELECT+" WHERE pr.participant_id=?",(pid,)).fetchall()
    mine=[_research_dict(con,r) for r in rows]; con.close()
    contributions=[]
    for item in list_research(db,"all"):
        for post in list_posts(db,item["id"]):
            if post["participant_id"]==pid:
                contributions.append({**post,"research_title":item["title"]})
    contributions.sort(key=lambda x:x["created_at"],reverse=True)
    rank=ranking(db)
    my_rank=next((i+1 for i,r in enumerate(rank) if r["name"]==me["name"]),None)
    return {"participant":me,"balance":me["balance"],"payments":payments,
            "credit_ledger":ledger,"my_research":mine,"contributions":contributions,
            "points":points,"points_total":sum(x["points"] for x in points),
            "ranking":rank,"my_rank":my_rank,
            "notifications":list_notifications(db,pid)}
