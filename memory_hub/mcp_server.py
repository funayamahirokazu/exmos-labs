#!/usr/bin/env python3
"""ExMOS Memory Hub MCP server (stdio, JSON-RPC 2.0, stdlib only).

Meaningful tools, not just add/search:
  record_experience / propose_claim / challenge_claim / record_decision /
  recall_with_provenance / list_tasks / request_approval
Any MCP client (Claude, ChatGPT, Gemini, local models) can share the same ledger.
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import memory_hub as mh

DB = os.environ.get("EXMOS_DB", mh.DB_DEFAULT)
TOOLS = [
    {"name": "record_experience", "description": "経験・出来事を記録する",
     "inputSchema": {"type": "object", "properties": {
         "title": {"type": "string"}, "body": {"type": "string"},
         "author": {"type": "string"}, "source": {"type": "string"}},
         "required": ["title", "body"]}},
    {"name": "propose_claim", "description": "主張・仮説を確信度付きで提案する",
     "inputSchema": {"type": "object", "properties": {
         "title": {"type": "string"}, "body": {"type": "string"},
         "author": {"type": "string"}, "source": {"type": "string"},
         "confidence": {"type": "number"}}, "required": ["title", "body"]}},
    {"name": "challenge_claim", "description": "既存の主張・判断に反証を付ける",
     "inputSchema": {"type": "object", "properties": {
         "target_id": {"type": "string"}, "title": {"type": "string"},
         "body": {"type": "string"}, "author": {"type": "string"}},
         "required": ["target_id", "title", "body"]}},
    {"name": "record_decision", "description": "判断と理由を記録する",
     "inputSchema": {"type": "object", "properties": {
         "title": {"type": "string"}, "body": {"type": "string"},
         "author": {"type": "string"}, "source": {"type": "string"}},
         "required": ["title", "body"]}},
    {"name": "recall_with_provenance", "description": "出典・確信度・状態付きで記憶を検索する",
     "inputSchema": {"type": "object", "properties": {"query": {"type": "string"}},
                     "required": ["query"]}},
    {"name": "list_tasks", "description": "CEOタスク一覧", "inputSchema": {"type": "object", "properties": {}}},
    {"name": "request_approval", "description": "人間承認を申請する（支払い/契約/公開/送信等）",
     "inputSchema": {"type": "object", "properties": {
         "category": {"type": "string"}, "title": {"type": "string"},
         "requested_by": {"type": "string"}}, "required": ["category", "title"]}},
]

def call_tool(name, a):
    author = a.get("author", "mcp-client")
    if name == "record_experience":
        return {"id": mh.add_memory(DB, "experience", a["title"], a["body"], author, a.get("source", ""))}
    if name == "propose_claim":
        return {"id": mh.add_memory(DB, "knowledge", a["title"], a["body"], author,
                                     a.get("source", ""), confidence=a.get("confidence", 0.5))}
    if name == "challenge_claim":
        rid = mh.add_memory(DB, "refutation", a["title"], a["body"], author)
        mh.link_memories(DB, rid, a["target_id"], "refutes", author)
        return {"id": rid, "refutes": a["target_id"]}
    if name == "record_decision":
        return {"id": mh.add_memory(DB, "decision", a["title"], a["body"], author, a.get("source", ""))}
    if name == "recall_with_provenance":
        return {"results": mh.search_memories(DB, a["query"])}
    if name == "list_tasks":
        return {"tasks": mh.list_tasks(DB)}
    if name == "request_approval":
        return {"id": mh.request_approval(DB, a["category"], a["title"], a.get("requested_by", author))}
    raise ValueError(f"unknown tool {name}")

def handle(req):
    method, rid = req.get("method"), req.get("id")
    try:
        if method == "initialize":
            result = {"protocolVersion": "2025-06-18",
                      "capabilities": {"tools": {}},
                      "serverInfo": {"name": "exmos-memory-hub", "version": "0.2.0"}}
        elif method == "tools/list":
            result = {"tools": TOOLS}
        elif method == "tools/call":
            p = req["params"]
            out = call_tool(p["name"], p.get("arguments", {}))
            result = {"content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False)}]}
        elif method == "ping":
            result = {}
        else:
            return {"jsonrpc": "2.0", "id": rid,
                    "error": {"code": -32601, "message": f"method not found: {method}"}}
        return {"jsonrpc": "2.0", "id": rid, "result": result}
    except Exception as e:
        return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32000, "message": str(e)}}

def main():
    mh.init_db(DB)
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        req = json.loads(line)
        if "id" not in req:  # notification
            continue
        sys.stdout.write(json.dumps(handle(req), ensure_ascii=False) + "\n")
        sys.stdout.flush()

if __name__ == "__main__":
    main()
