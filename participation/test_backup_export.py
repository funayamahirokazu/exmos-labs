"""Admin encrypted backup export (2026-12-24).

The weekly backup must not depend on a locally held Turso token
staying valid across rotations, so the running site serves an
admin-gated, passphrase-encrypted full backup instead.
"""
import os, sys, tempfile, threading, unittest, urllib.error, urllib.request
from http.server import ThreadingHTTPServer
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "..", "org"))
import participation as P
import app as A
import backup as bk


class TestBackupExport(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "t.db"); P.init(self.db)
        P.register(self.db, "U", "u@example.com", "pw123456")
        os.environ["EXMOS_ADMIN_TOKEN"] = "test-admin-token"
        self.server = ThreadingHTTPServer(("127.0.0.1", 0),
                                          A.make_handler(self.db))
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever,
                         daemon=True).start()

    def tearDown(self):
        self.server.shutdown(); self.tmp.cleanup()
        os.environ.pop("EXMOS_ADMIN_TOKEN", None)

    def _post(self, headers):
        req = urllib.request.Request(
            self.base + "/admin/backup-export", data=b"", method="POST",
            headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def test_requires_admin_token(self):
        code, _ = self._post({"X-Backup-Passphrase": "x" * 20})
        self.assertEqual(code, 401)

    def test_requires_passphrase(self):
        code, _ = self._post({"Authorization": "Bearer test-admin-token"})
        self.assertEqual(code, 400)

    def test_encrypted_roundtrip_via_fetch(self):
        out = os.path.join(self.tmp.name, "backups")
        result = bk.fetch_remote_backup(
            self.base, out, admin_token="test-admin-token",
            passphrase="test-passphrase-1234")
        self.assertTrue(result["encrypted"])
        self.assertGreater(result["rows"], 0)
        with open(result["path"], "rb") as f:
            self.assertTrue(f.read().startswith(b"EXMOSBK1"))
        checked = bk.verify_backup(result["path"], "test-passphrase-1234")
        self.assertEqual(checked["counts"]["participants"], 1)
        with self.assertRaises(ValueError):
            bk.verify_backup(result["path"], "wrong-passphrase-1234")


if __name__ == "__main__":
    unittest.main()
