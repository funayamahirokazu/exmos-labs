#!/usr/bin/env python3
"""ExMOS Memory Hub - minimal working prototype (stdlib only).

Experience-memory store shared by humans and AI agents.
- SQLite storage (portable, vendor-independent), JSONL export/import
- Memories: experience / decision / knowledge / refutation / report
- Links between memories, tasks for the CEO agent, human-approval queue
- CLI + HTTP REST API + tiny web UI. No external dependencies.
"""
import argparse, hmac, json, os, sqlite3, sys, threading, uuid
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

DB_DEFAULT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "exmos.db")
MEMORY_TYPES = {"experience", "decision", "knowledge", "refutation", "report", "conversation"}
APPROVAL_CATEGORIES = {"payment", "contract", "external_send", "publish", "personal_data", "irreversible"}

def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

JST = timezone(timedelta(hours=9))  # 日本標準時（夏時間なし）

def today_jst():
    """日次レポートの日付は運用タイムゾーン（Asia/Tokyo）の日付を使う。"""
    return datetime.now(JST).date().isoformat()

def connect(db=DB_DEFAULT):
    # 外部DB永続化: EXMOS_TURSO_* が設定された本番/検証環境ではTurso
    # (libSQL, SQLite互換) を使う。ローカル・テストは従来どおりSQLite
    # ファイル。詳細は docs/DB_PERSISTENCE_2026-12-22.md。
    try:
        from . import turso_http
    except ImportError:  # scriptとして直接実行された場合
        import turso_http
    if turso_http.configured() and db in (DB_DEFAULT, os.environ.get("EXMOS_DB")):
        con = turso_http.Connection()
        con.queue_prefix("PRAGMA foreign_keys=ON")  # same round trip
        return con
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    return con

_init_done = set()
_init_lock = threading.Lock()

def _turso_mode(db):
    try:
        from . import turso_http
    except ImportError:
        import turso_http
    return turso_http.configured() and db in (DB_DEFAULT, os.environ.get("EXMOS_DB"))

def init_db(db=DB_DEFAULT):
    # Remote DB: schema init is many round trips, so run it once per
    # process instead of on every function call. Local SQLite init is
    # cheap and stays unconditional (tests use fresh temp files).
    if _turso_mode(db):
        with _init_lock:
            if "memory_hub" in _init_done:
                return db
            _init_db_once(db)
            _init_done.add("memory_hub")
            return db
    return _init_db_once(db)

def _init_db_once(db=DB_DEFAULT):
    con = connect(db)
    con.executescript("""
    CREATE TABLE IF NOT EXISTS memories(
      id TEXT PRIMARY KEY, type TEXT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL,
      source TEXT DEFAULT '', evidence TEXT DEFAULT '', author TEXT NOT NULL,
      tags TEXT DEFAULT '[]', status TEXT DEFAULT 'active', confidence REAL DEFAULT 0.5,
      supersedes TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS links(
      id TEXT PRIMARY KEY, from_id TEXT NOT NULL REFERENCES memories(id),
      to_id TEXT NOT NULL REFERENCES memories(id), relation TEXT NOT NULL, created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS tasks(
      id TEXT PRIMARY KEY, title TEXT NOT NULL, detail TEXT DEFAULT '', owner TEXT NOT NULL,
      status TEXT DEFAULT 'todo', priority INTEGER DEFAULT 3, approval_required INTEGER DEFAULT 0,
      due TEXT DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS approvals(
      id TEXT PRIMARY KEY, category TEXT NOT NULL, title TEXT NOT NULL, detail TEXT DEFAULT '',
      requested_by TEXT NOT NULL, status TEXT DEFAULT 'pending', decided_by TEXT DEFAULT '',
      created_at TEXT NOT NULL, decided_at TEXT DEFAULT '');
    CREATE TABLE IF NOT EXISTS events(
      id TEXT PRIMARY KEY, actor TEXT NOT NULL, action TEXT NOT NULL, target TEXT DEFAULT '',
      detail TEXT DEFAULT '', created_at TEXT NOT NULL);
    """)
    con.commit(); con.close()
    return db

def _event(con, actor, action, target="", detail=""):
    con.execute("INSERT INTO events VALUES(?,?,?,?,?,?)",
                (uuid.uuid4().hex[:12], actor, action, target, detail, now()))

def add_memory(db, type_, title, body, author, source="", evidence="", tags=None,
               confidence=0.5, supersedes=None):
    if type_ not in MEMORY_TYPES:
        raise ValueError(f"type must be one of {sorted(MEMORY_TYPES)}")
    if not (0.0 <= float(confidence) <= 1.0):
        raise ValueError("confidence must be 0..1")
    init_db(db); con = connect(db)
    mid = uuid.uuid4().hex[:12]
    con.execute("INSERT INTO memories VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (mid, type_, title, body, source, evidence, author,
                 json.dumps(tags or [], ensure_ascii=False), "active",
                 float(confidence), supersedes, now(), now()))
    if supersedes:  # keep history: old entry is superseded, never deleted
        con.execute("UPDATE memories SET status='superseded',updated_at=? WHERE id=?", (now(), supersedes))
    _event(con, author, "memory.add", mid, title)
    con.commit(); con.close()
    return mid

def search_memories(db, query="", type_=None, tag=None, limit=50):
    init_db(db); con = connect(db)
    sql = "SELECT * FROM memories WHERE 1=1"; args = []
    if query:
        sql += " AND (title LIKE ? OR body LIKE ? OR source LIKE ?)"; args += [f"%{query}%"] * 3
    if type_:
        sql += " AND type=?"; args.append(type_)
    sql += " ORDER BY created_at DESC LIMIT ?"; args.append(int(limit))
    rows = [dict(r) for r in con.execute(sql, args)]
    con.close()
    if tag:
        rows = [r for r in rows if tag in json.loads(r["tags"] or "[]")]
    for r in rows:
        r["tags"] = json.loads(r["tags"] or "[]")
    return rows

def link_memories(db, from_id, to_id, relation, actor="knowledge"):
    init_db(db); con = connect(db)
    lid = uuid.uuid4().hex[:12]
    con.execute("INSERT INTO links VALUES(?,?,?,?,?)", (lid, from_id, to_id, relation, now()))
    _event(con, actor, "memory.link", from_id, f"{relation}->{to_id}")
    con.commit(); con.close()
    return lid

def add_task(db, title, owner, detail="", priority=3, approval_required=False, due=""):
    init_db(db); con = connect(db)
    tid = uuid.uuid4().hex[:12]
    con.execute("INSERT INTO tasks VALUES(?,?,?,?,?,?,?,?,?,?)",
                (tid, title, detail, owner, "todo", int(priority),
                 1 if approval_required else 0, due, now(), now()))
    _event(con, "ceo", "task.add", tid, title)
    con.commit(); con.close()
    return tid

def list_tasks(db, status=None):
    init_db(db); con = connect(db)
    q = "SELECT * FROM tasks" + (" WHERE status=?" if status else "") + " ORDER BY priority,created_at"
    rows = [dict(r) for r in con.execute(q, (status,) if status else ())]
    con.close(); return rows

def update_task(db, task_id, status):
    if status not in {"todo", "doing", "blocked", "done", "cancelled"}:
        raise ValueError("bad status")
    init_db(db); con = connect(db)
    cur = con.execute("UPDATE tasks SET status=?,updated_at=? WHERE id=?", (status, now(), task_id))
    _event(con, "ceo", "task.update", task_id, status)
    con.commit(); con.close()
    return cur.rowcount == 1

def request_approval(db, category, title, requested_by, detail=""):
    if category not in APPROVAL_CATEGORIES:
        raise ValueError(f"category must be one of {sorted(APPROVAL_CATEGORIES)}")
    init_db(db); con = connect(db)
    aid = uuid.uuid4().hex[:12]
    con.execute("INSERT INTO approvals VALUES(?,?,?,?,?,?,?,?,?)",
                (aid, category, title, detail, requested_by, "pending", "", now(), ""))
    _event(con, requested_by, "approval.request", aid, title)
    con.commit(); con.close()
    return aid

def decide_approval(db, approval_id, approved, decided_by="human"):
    init_db(db); con = connect(db)
    cur = con.execute("UPDATE approvals SET status=?,decided_by=?,decided_at=? WHERE id=? AND status='pending'",
                      ("approved" if approved else "rejected", decided_by, now(), approval_id))
    _event(con, decided_by, "approval.decide", approval_id, "approved" if approved else "rejected")
    con.commit(); con.close()
    return cur.rowcount == 1

def list_approvals(db, status="pending"):
    init_db(db); con = connect(db)
    rows = [dict(r) for r in con.execute(
        "SELECT * FROM approvals WHERE status=? ORDER BY created_at", (status,))]
    con.close(); return rows

def daily_report(db):
    init_db(db); con = connect(db)
    counts = {r[0]: r[1] for r in con.execute("SELECT status,COUNT(*) FROM tasks GROUP BY status")}
    mem = con.execute("SELECT COUNT(*) FROM memories WHERE status='active'").fetchone()[0]
    pend = con.execute("SELECT COUNT(*) FROM approvals WHERE status='pending'").fetchone()[0]
    recent = [dict(r) for r in con.execute(
        "SELECT actor,action,target,detail,created_at FROM events ORDER BY created_at DESC LIMIT 20")]
    con.close()
    lines = [f"# ExMOS Labs 日次経営レポート ({today_jst()})", "",
             f"- 有効な記憶: {mem} 件", f"- タスク: {counts or 'なし'}",
             f"- 人間の承認待ち: {pend} 件", "", "## 直近の活動"]
    lines += [f"- {e['created_at']} [{e['actor']}] {e['action']} {e['detail']}" for e in recent] or ["- なし"]
    lines += ["", "## 承認待ち"]
    lines += [f"- [{a['category']}] {a['title']} (by {a['requested_by']})" for a in list_approvals(db)] or ["- なし"]
    lines += ["", "## 未完了タスク"]
    lines += [f"- P{t['priority']} [{t['owner']}] {t['title']} ({t['status']})"
              for t in list_tasks(db) if t["status"] not in ("done", "cancelled")] or ["- なし"]
    return "\n".join(lines) + "\n"

def export_jsonl(db, path):
    init_db(db); con = connect(db); n = 0
    with open(path, "w", encoding="utf-8") as f:
        for table in ("memories", "links", "tasks", "approvals", "events"):
            for r in con.execute(f"SELECT * FROM {table}"):
                f.write(json.dumps({"table": table, "row": dict(r)}, ensure_ascii=False) + "\n"); n += 1
    con.close(); return n

# ---- HTTP API (future external-AI connection point; MCP adapter wraps these) ----
UI = """<!doctype html><meta charset=utf-8><title>ExMOS Memory Hub</title>
<h1>ExMOS Memory Hub</h1><p>現理を見出だし、体験を共有し、未来へ継なぐ</p>
<input id=q placeholder="検索"> <button onclick=go()>検索</button><pre id=out></pre>
<script>async function go(){let r=await fetch('/memories?q='+encodeURIComponent(q.value));
out.textContent=JSON.stringify(await r.json(),null,2)} go()</script>"""

def _unauthenticated_local_opt_in():
    """Explicit local-development opt-in for unauthenticated writes.

    Fail-safe default: without EXMOS_API_TOKEN, POST writes are refused
    unless the operator deliberately sets
    EXMOS_ALLOW_UNAUTHENTICATED_LOCAL_API=1 (or serve --allow-unauthenticated-local).
    The server only binds 127.0.0.1, but a forgotten token must not
    silently open writes to any local process / forwarded port.
    """
    return os.environ.get("EXMOS_ALLOW_UNAUTHENTICATED_LOCAL_API", "").strip().lower() in ("1", "true", "yes")

def make_handler(db, allow_unauthenticated_local=False):
    class H(BaseHTTPRequestHandler):
        def _send(self, code, body, ctype="application/json"):
            data = body.encode() if isinstance(body, str) else json.dumps(body, ensure_ascii=False).encode()
            self.send_response(code); self.send_header("Content-Type", ctype + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
        def do_GET(self):
            u = urlparse(self.path); qs = parse_qs(u.query)
            try:
                if u.path == "/": self._send(200, UI, "text/html")
                elif u.path == "/health": self._send(200, {"ok": True, "service": "ExMOS Memory Hub"})
                elif u.path == "/memories": self._send(200, search_memories(db, qs.get("q", [""])[0], qs.get("type", [None])[0]))
                elif u.path == "/tasks": self._send(200, list_tasks(db, qs.get("status", [None])[0]))
                elif u.path == "/approvals": self._send(200, list_approvals(db))
                elif u.path == "/report": self._send(200, daily_report(db), "text/markdown")
                else: self._send(404, {"error": "not found"})
            except Exception as e: self._send(500, {"error": str(e)})
        def do_POST(self):
            u = urlparse(self.path)
            try:
                token = os.environ.get("EXMOS_API_TOKEN")
                if token:
                    if not hmac.compare_digest(self.headers.get("Authorization") or "",
                                               f"Bearer {token}"):
                        return self._send(401, {"error": "unauthorized"})
                elif not (allow_unauthenticated_local or _unauthenticated_local_opt_in()):
                    return self._send(503, {"error": "writes disabled: set EXMOS_API_TOKEN, "
                                            "or EXMOS_ALLOW_UNAUTHENTICATED_LOCAL_API=1 "
                                            "for explicit local development only"})
                length = int(self.headers.get("Content-Length", 0))
                if length > 1_000_000:
                    return self._send(413, {"error": "request too large"})
                body = json.loads(self.rfile.read(length) or b"{}")
                if u.path == "/memories":
                    self._send(201, {"id": add_memory(db, body["type"], body["title"], body["body"],
                               body.get("author", "unknown"), body.get("source", ""), body.get("evidence", ""),
                               body.get("tags"), body.get("confidence", 0.5), body.get("supersedes"))})
                elif u.path == "/tasks":
                    self._send(201, {"id": add_task(db, body["title"], body["owner"], body.get("detail", ""),
                               body.get("priority", 3), body.get("approval_required", False), body.get("due", ""))})
                elif u.path == "/approvals":
                    self._send(201, {"id": request_approval(db, body["category"], body["title"],
                               body.get("requested_by", "unknown"), body.get("detail", ""))})
                else: self._send(404, {"error": "not found"})
            except Exception as e: self._send(400, {"error": str(e)})
        def log_message(self, *a): pass
    return H

def serve(db, port=8765, allow_unauthenticated_local=False):
    init_db(db)
    print(f"ExMOS Memory Hub: http://127.0.0.1:{port}  (db={db})")
    if os.environ.get("EXMOS_API_TOKEN"):
        print("POST writes require Authorization: Bearer <EXMOS_API_TOKEN>")
    elif allow_unauthenticated_local or _unauthenticated_local_opt_in():
        print("WARNING: unauthenticated POST writes enabled by explicit local opt-in")
    else:
        print("POST writes disabled (fail-safe): set EXMOS_API_TOKEN to enable")
    ThreadingHTTPServer(("127.0.0.1", port),
                        make_handler(db, allow_unauthenticated_local)).serve_forever()

def main(argv=None):
    p = argparse.ArgumentParser(prog="memory_hub")
    p.add_argument("--db", default=DB_DEFAULT)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init"); sub.add_parser("report"); sub.add_parser("tasks"); sub.add_parser("approvals")
    a = sub.add_parser("add"); a.add_argument("--type", required=True); a.add_argument("--title", required=True)
    a.add_argument("--body", required=True); a.add_argument("--author", default="human")
    a.add_argument("--source", default=""); a.add_argument("--evidence", default="")
    a.add_argument("--tags", default=""); a.add_argument("--confidence", type=float, default=0.5)
    a.add_argument("--supersedes", default=None)
    s = sub.add_parser("search"); s.add_argument("query", nargs="?", default=""); s.add_argument("--type", default=None)
    t = sub.add_parser("task-add"); t.add_argument("--title", required=True); t.add_argument("--owner", required=True)
    t.add_argument("--priority", type=int, default=3); t.add_argument("--approval", action="store_true")
    u = sub.add_parser("task-update"); u.add_argument("id"); u.add_argument("status")
    r = sub.add_parser("approval-request"); r.add_argument("--category", required=True)
    r.add_argument("--title", required=True); r.add_argument("--by", default="ceo")
    d = sub.add_parser("approval-decide"); d.add_argument("id"); d.add_argument("decision", choices=["approve", "reject"])
    e = sub.add_parser("export"); e.add_argument("path")
    v = sub.add_parser("serve"); v.add_argument("--port", type=int, default=8765)
    v.add_argument("--allow-unauthenticated-local", action="store_true",
                   help="explicit local-dev opt-in: allow POST writes without EXMOS_API_TOKEN")
    args = p.parse_args(argv); db = args.db
    if args.cmd == "init": print(init_db(db))
    elif args.cmd == "add":
        print(add_memory(db, args.type, args.title, args.body, args.author, args.source, args.evidence,
                         [t for t in args.tags.split(",") if t], args.confidence, args.supersedes))
    elif args.cmd == "search": print(json.dumps(search_memories(db, args.query, args.type), ensure_ascii=False, indent=2))
    elif args.cmd == "task-add": print(add_task(db, args.title, args.owner, priority=args.priority, approval_required=args.approval))
    elif args.cmd == "tasks": print(json.dumps(list_tasks(db), ensure_ascii=False, indent=2))
    elif args.cmd == "task-update": print(update_task(db, args.id, args.status))
    elif args.cmd == "approval-request": print(request_approval(db, args.category, args.title, args.by))
    elif args.cmd == "approvals": print(json.dumps(list_approvals(db), ensure_ascii=False, indent=2))
    elif args.cmd == "approval-decide": print(decide_approval(db, args.id, args.decision == "approve"))
    elif args.cmd == "report": print(daily_report(db))
    elif args.cmd == "export": print(export_jsonl(db, args.path))
    elif args.cmd == "serve": serve(db, args.port, args.allow_unauthenticated_local)

if __name__ == "__main__":
    main()
