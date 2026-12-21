"""Memory backend adapters: keep ExMOS data portable across Mem0 / Letta / others.

正本はExMOS側（SQLite + JSONL）。外部基盤は交換可能な補助索引として扱い、
移行用ペイロード変換を純関数として用意する（外部サービス未接続でもテスト可能）。
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import memory_hub as mh

class NotConfigured(RuntimeError):
    pass

class SQLiteBackend:
    """Default backend: local SQLite, zero cost, full export."""
    name = "exmos-sqlite"
    def __init__(self, db=mh.DB_DEFAULT):
        self.db = db; mh.init_db(db)
    def add(self, **kw):
        return mh.add_memory(self.db, kw["type"], kw["title"], kw["body"], kw["author"],
                             kw.get("source", ""), kw.get("evidence", ""), kw.get("tags"),
                             kw.get("confidence", 0.5), kw.get("supersedes"))
    def search(self, query="", **kw):
        return mh.search_memories(self.db, query, kw.get("type"))
    def export(self, path):
        return mh.export_jsonl(self.db, path)

def import_jsonl(db, path):
    """Restore memories from a JSONL export into a (new) SQLite DB. Returns count."""
    mh.init_db(db); con = mh.connect(db); n = 0
    cols = {"memories": 13, "links": 5, "tasks": 10, "approvals": 9, "events": 6}
    with open(path, encoding="utf-8") as f:
        for line in f:
            rec = json.loads(line); table, row = rec["table"], rec["row"]
            if table not in cols:
                continue
            keys = list(row.keys())
            con.execute(f"INSERT OR IGNORE INTO {table}({','.join(keys)}) VALUES({','.join('?'*len(keys))})",
                        [row[k] for k in keys])
            n += 1
    con.commit(); con.close(); return n

def to_mem0_payload(memory):
    """Map an ExMOS memory to a Mem0-style add payload (migration / auxiliary index)."""
    return {"messages": [{"role": "user", "content": f"{memory['title']}\n{memory['body']}"}],
            "user_id": "exmos-labs", "agent_id": memory.get("author", "unknown"),
            "metadata": {"exmos_id": memory["id"], "type": memory["type"],
                         "source": memory.get("source", ""), "confidence": memory.get("confidence"),
                         "status": memory.get("status", "active")}}

def to_letta_payload(memory):
    """Map an ExMOS memory to a Letta-style archival passage (migration / auxiliary index)."""
    return {"text": f"[{memory['type']}] {memory['title']}\n{memory['body']}\n出典: {memory.get('source','')}",
            "tags": [memory["type"], f"author:{memory.get('author','unknown')}"]}

class ExternalBackend:
    """Mem0 / Letta adapter shell. Requires explicit configuration + human approval
    before any data leaves ExMOS (external_send / personal_data gate)."""
    def __init__(self, kind, endpoint=None, api_key_env=None):
        self.kind = kind; self.endpoint = endpoint; self.api_key_env = api_key_env
    def _require(self):
        if not self.endpoint or not (self.api_key_env and os.environ.get(self.api_key_env)):
            raise NotConfigured(
                f"{self.kind} is not configured. Set endpoint and {self.api_key_env} "
                "after human approval; ExMOS SQLite remains the source of truth.")
    def add(self, **kw):
        self._require(); raise NotImplementedError("wire to vendor SDK after approval")
    def search(self, query="", **kw):
        self._require(); raise NotImplementedError("wire to vendor SDK after approval")
