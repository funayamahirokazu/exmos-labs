import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import memory_hub as mh, adapters, mcp_server

class TestAdapters(unittest.TestCase):
    def setUp(self):
        self.db = os.path.join(tempfile.mkdtemp(), "t.db"); mh.init_db(self.db)
    def test_export_import_roundtrip(self):
        mh.add_memory(self.db, "decision", "移行テスト", "JSONLで移せる", "ceo", source="test")
        out = os.path.join(tempfile.mkdtemp(), "e.jsonl")
        adapters.SQLiteBackend(self.db).export(out)
        db2 = os.path.join(tempfile.mkdtemp(), "t2.db")
        self.assertGreater(adapters.import_jsonl(db2, out), 0)
        self.assertEqual(mh.search_memories(db2, "移行")[0]["title"], "移行テスト")
    def test_migration_payloads(self):
        m = {"id": "x1", "type": "decision", "title": "T", "body": "B", "author": "ceo",
             "source": "s", "confidence": 0.9, "status": "active"}
        self.assertEqual(adapters.to_mem0_payload(m)["metadata"]["exmos_id"], "x1")
        self.assertIn("[decision] T", adapters.to_letta_payload(m)["text"])
    def test_external_requires_config(self):
        with self.assertRaises(adapters.NotConfigured):
            adapters.ExternalBackend("mem0").add(type="knowledge", title="t", body="b", author="ceo")

class TestMcp(unittest.TestCase):
    def test_tools_list_and_call(self):
        mcp_server.DB = os.path.join(tempfile.mkdtemp(), "m.db"); mh.init_db(mcp_server.DB)
        r = mcp_server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        names = [t["name"] for t in r["result"]["tools"]]
        self.assertIn("challenge_claim", names); self.assertIn("recall_with_provenance", names)
        r = mcp_server.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                               "params": {"name": "record_decision",
                                          "arguments": {"title": "MCP決定", "body": "共有台帳", "author": "ceo"}}})
        self.assertIn("id", r["result"]["content"][0]["text"])

if __name__ == "__main__":
    unittest.main()
