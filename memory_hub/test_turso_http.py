import os, sqlite3, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import turso_http
import memory_hub as mh


class FakeTurso:
    """Hrana pipelineを実SQLiteで再現するモック輸送。"""
    def __init__(self):
        self.con = sqlite3.connect(":memory:")
        self.con.isolation_level = None  # BEGIN/COMMITを明示制御
        self.payloads = []

    def __call__(self, payload):
        self.payloads.append(payload)
        results = []
        for req in payload["requests"]:
            if req["type"] == "close":
                results.append({"type": "ok",
                                "response": {"type": "close"}})
                continue
            stmt = req["stmt"]
            params = [turso_http._decode(a) for a in stmt.get("args", [])]
            try:
                cur = self.con.execute(stmt["sql"], params)
                cols = [{"name": d[0]} for d in (cur.description or [])]
                rows = [[turso_http._encode(v) for v in row]
                        for row in cur.fetchall()]
                results.append({"type": "ok", "response": {
                    "type": "execute", "result": {
                        "cols": cols, "rows": rows,
                        "affected_row_count": max(cur.rowcount, 0),
                        "last_insert_rowid": cur.lastrowid}}})
            except sqlite3.Error as e:
                results.append({"type": "error",
                                "error": {"message": str(e)}})
        return {"baton": "fake-baton", "results": results}


class TestTursoHttp(unittest.TestCase):
    def setUp(self):
        self.fake = FakeTurso()
        self.con = turso_http.Connection(
            url="libsql://exmos-test.turso.io", token="dummy",
            transport=self.fake)

    def test_url_normalized(self):
        self.assertEqual(self.con.base, "https://exmos-test.turso.io")

    def test_crud_and_row_access(self):
        self.con.executescript(
            "CREATE TABLE t(id TEXT PRIMARY KEY, n INTEGER, f REAL, b BLOB);")
        cur = self.con.execute("INSERT INTO t VALUES(?,?,?,?)",
                               ("a", 3, 1.5, b"\x00\x01"))
        self.assertEqual(cur.rowcount, 1)
        self.con.commit()
        row = self.con.execute("SELECT * FROM t WHERE id=?",
                               ("a",)).fetchone()
        self.assertEqual(row["n"], 3)
        self.assertEqual(row[0], "a")
        self.assertEqual(row["f"], 1.5)
        self.assertEqual(row["b"], b"\x00\x01")
        self.assertEqual(row.keys(), ["id", "n", "f", "b"])
        self.assertIsNone(self.con.execute(
            "SELECT * FROM t WHERE id=?", ("x",)).fetchone())

    def test_implicit_transaction_rollback(self):
        self.con.executescript("CREATE TABLE t(id TEXT);")
        self.con.execute("INSERT INTO t VALUES('a')")
        self.con.rollback()
        rows = self.con.execute("SELECT * FROM t").fetchall()
        self.assertEqual(rows, [])

    def test_explicit_begin_immediate(self):
        self.con.executescript("CREATE TABLE t(id TEXT);")
        self.con.execute("BEGIN IMMEDIATE")
        self.con.execute("INSERT INTO t VALUES('a')")
        self.con.commit()
        self.assertEqual(len(self.con.execute(
            "SELECT * FROM t").fetchall()), 1)

    def test_integrity_error_mapping(self):
        self.con.executescript("CREATE TABLE t(id TEXT PRIMARY KEY);")
        self.con.execute("INSERT INTO t VALUES('a')")
        self.con.commit()
        with self.assertRaises(sqlite3.IntegrityError):
            self.con.execute("INSERT INTO t VALUES('a')")
        self.con.rollback()

    def test_close_rolls_back_open_transaction(self):
        self.con.executescript("CREATE TABLE t(id TEXT);")
        self.con.execute("INSERT INTO t VALUES('a')")
        self.con.close()
        con2 = turso_http.Connection(url="https://x.turso.io", token="d",
                                     transport=self.fake)
        self.assertEqual(con2.execute("SELECT * FROM t").fetchall(), [])

    def test_not_configured_by_default(self):
        env = {k: os.environ.pop(k, None) for k in
               ("EXMOS_TURSO_DATABASE_URL", "EXMOS_TURSO_AUTH_TOKEN")}
        try:
            self.assertFalse(turso_http.configured())
        finally:
            for k, v in env.items():
                if v is not None:
                    os.environ[k] = v

    def test_memory_hub_flow_over_turso(self):
        # mh.connectの切替: 環境変数ありでTurso経由、なしでローカル
        orig = turso_http.Connection
        turso_http.Connection = lambda: orig(
            url="https://x.turso.io", token="d", transport=self.fake)
        os.environ["EXMOS_TURSO_DATABASE_URL"] = "libsql://x.turso.io"
        os.environ["EXMOS_TURSO_AUTH_TOKEN"] = "dummy"
        try:
            mh.init_db(mh.DB_DEFAULT)
            mid = mh.add_memory(mh.DB_DEFAULT, "experience", "題",
                                "本文", "tester")
            rows = mh.search_memories(mh.DB_DEFAULT, "題") \
                if hasattr(mh, "search_memories") else None
            con = mh.connect(mh.DB_DEFAULT)
            row = con.execute("SELECT title FROM memories WHERE id=?",
                              (mid,)).fetchone()
            con.close()
            self.assertEqual(row["title"], "題")
        finally:
            turso_http.Connection = orig
            del os.environ["EXMOS_TURSO_DATABASE_URL"]
            del os.environ["EXMOS_TURSO_AUTH_TOKEN"]


if __name__ == "__main__":
    unittest.main()
