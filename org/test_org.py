import os, sqlite3, sys, tempfile, unittest
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "memory_hub"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "participation"))
import llm_adapter as la
import orchestrator as orch
import backup as bk

class TestLlmAdapter(unittest.TestCase):
    def test_fallback_without_key(self):
        os.environ.pop("GEMINI_API_KEY", None)
        self.assertEqual(la.generate("テスト", "public")["provider"], "local-fallback")
    def test_confidential_refused(self):
        with self.assertRaises(la.Refused):
            la.generate("秘密", "confidential")
        with self.assertRaises(la.Refused):
            la.generate("個人情報", "personal")
    def test_mock_transport(self):
        mock = lambda p: {"candidates": [{"content": {"parts": [{"text": "応答"}]}}]}
        self.assertEqual(la.generate("hi", "public", transport=mock)["text"], "応答")

class TestCriticVerify(unittest.TestCase):
    def test_verify_requires_artifact_source_confidence(self):
        ok, checks = orch.critic_verify("rnd", {"ok": True, "artifact": __file__,
                                                 "source": "test", "confidence": 0.9})
        self.assertTrue(ok)
        ok, _ = orch.critic_verify("rnd", {"ok": True, "artifact": "/nonexistent",
                                           "source": "", "confidence": None})
        self.assertFalse(ok)

class TestBackupEncryption(unittest.TestCase):
    def test_roundtrip_and_tamper_detection(self):
        blob=bk.encrypt_bytes(b"hello exmos\n"*100,"correct horse")
        self.assertNotIn(b"hello exmos",blob)
        self.assertEqual(bk.decrypt_bytes(blob,"correct horse"),b"hello exmos\n"*100)
        with self.assertRaises(ValueError):
            bk.decrypt_bytes(blob,"wrong")
        tampered=blob[:-1]+bytes([blob[-1]^1])
        with self.assertRaises(ValueError):
            bk.decrypt_bytes(tampered,"correct horse")

class TestFullBackup(unittest.TestCase):
    def setUp(self):
        import memory_hub as mh
        import participation as part
        self.mh = mh
        self.dir = tempfile.mkdtemp()
        self.db = os.path.join(self.dir, "src.db")
        part.init(self.db)  # memory tables + all participation tables
        mh.add_memory(self.db, "knowledge", "主張", "本文", "research")
        con = sqlite3.connect(self.db)
        con.execute("INSERT INTO participants(id,name,email,password_hash,created_at) "
                    "VALUES('p1','参加者','p1@example.jp','pbkdf2$dummyhash','2026-12-22')")
        con.execute("INSERT INTO credit_ledger VALUES('c1','p1',3,'grant','2099-01-01','2026-12-22')")
        con.execute("INSERT INTO proposals(id,participant_id,title,body,created_at) "
                    "VALUES('pr1','p1','研究','本文','2026-12-22')")
        con.execute("INSERT INTO discussion_posts(id,proposal_id,participant_id,body,created_at) "
                    "VALUES('d1','pr1','p1','投稿','2026-12-22')")
        con.execute("INSERT INTO sessions VALUES('tokhash','p1','csrfhash','2099-01-01','2026-12-22')")
        con.commit(); con.close()

    def test_sensitive_backup_refused_without_passphrase(self):
        out = os.path.join(self.dir, "bk")
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("EXMOS_BACKUP_PASSPHRASE", None)
            with self.assertRaises(ValueError):
                bk.backup(out, db=self.db)
        self.assertFalse(os.path.exists(out) and os.listdir(out))

    def test_encrypted_full_backup_and_restore_counts(self):
        out = os.path.join(self.dir, "bk")
        with mock.patch.dict(os.environ, {"EXMOS_BACKUP_PASSPHRASE": "test-pass"}):
            result = bk.backup(out, db=self.db)
        self.assertTrue(result["encrypted"])
        self.assertTrue(result["path"].endswith(".jsonl.gz.enc"))
        blob = open(result["path"], "rb").read()
        self.assertNotIn(b"p1@example.jp", blob)
        self.assertNotIn(b"dummyhash", blob)
        counts = result["counts"]
        # every table present, incl. participation side
        for t in ("memories", "participants", "credit_ledger", "credit_lots",
                  "proposals", "discussion_posts", "consent_records", "payments"):
            self.assertIn(t, counts)
        self.assertEqual(counts["participants"], 1)
        self.assertEqual(counts["discussion_posts"], 1)
        self.assertEqual(counts["sessions"], 0)  # live tokens never exported
        self.assertEqual(result["excluded_ephemeral_rows"], {"sessions": 1})
        # verify + restore reproduce counts; account survives, session does not
        checked = bk.verify_backup(result["path"], "test-pass")
        self.assertEqual(checked["counts"], counts)
        dest = os.path.join(self.dir, "restored.db")
        restored = bk.restore_backup(result["path"], dest, "test-pass")
        self.assertEqual(restored["counts"], counts)
        con = sqlite3.connect(dest)
        self.assertEqual(con.execute(
            "SELECT password_hash FROM participants WHERE id='p1'").fetchone()[0],
            "pbkdf2$dummyhash")
        self.assertEqual(con.execute("SELECT COUNT(*) FROM sessions").fetchone()[0], 0)
        con.close()
        with self.assertRaises(ValueError):  # never overwrite existing data
            bk.restore_backup(result["path"], dest, "test-pass")
        with self.assertRaises(ValueError):  # wrong passphrase
            bk.verify_backup(result["path"], "wrong")

    def test_attachment_compressed_and_restored(self):
        con = sqlite3.connect(self.db)
        payload = b"A" * 100000  # highly compressible attachment body
        con.execute("INSERT INTO attachments VALUES('att1','post1','a.txt',"
                    "'text/plain',?,?,'2026-12-22')", (len(payload), payload))
        con.commit(); con.close()
        out = os.path.join(self.dir, "bk3")
        with mock.patch.dict(os.environ, {"EXMOS_BACKUP_PASSPHRASE": "test-pass"}):
            result = bk.backup(out, db=self.db)
        self.assertEqual(result["attachment_count"], 1)
        self.assertEqual(result["attachment_bytes"], len(payload))
        self.assertLess(result["compressed_bytes"], result["raw_bytes"] // 5)
        dest = os.path.join(self.dir, "att-restored.db")
        bk.restore_backup(result["path"], dest, "test-pass")
        con = sqlite3.connect(dest)
        self.assertEqual(con.execute(
            "SELECT data FROM attachments WHERE id='att1'").fetchone()[0], payload)
        con.close()

    def test_memory_only_plaintext_backup_still_works(self):
        db = os.path.join(self.dir, "mem.db")
        self.mh.init_db(db)
        self.mh.add_memory(db, "experience", "初日", "本文", "coo")
        out = os.path.join(self.dir, "bk2")
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("EXMOS_BACKUP_PASSPHRASE", None)
            result = bk.backup(out, db=db)
        self.assertFalse(result["encrypted"])
        self.assertTrue(os.path.exists(result["path"] + ".sha256"))
        dest = os.path.join(self.dir, "mem-restored.db")
        self.assertEqual(bk.restore_backup(result["path"], dest)["counts"],
                         result["counts"])

if __name__ == "__main__":
    unittest.main()
