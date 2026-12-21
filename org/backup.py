#!/usr/bin/env python3
"""Memory Hub backup: JSONL export + SHA-256 + restore verification.

Usage: python3 org/backup.py <backup_dir>
Writes exmos_backup_<date>.jsonl and .sha256, then verifies the export
parses and row counts match the source DB. Backup files stay out of Git.
"""
import hashlib, json, os, sqlite3, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "memory_hub"))
import memory_hub as mh

def backup(backup_dir):
    os.makedirs(backup_dir, exist_ok=True)
    stamp = mh.now()[:10]
    path = os.path.join(backup_dir, f"exmos_backup_{stamp}.jsonl")
    n = mh.export_jsonl(mh.DB_DEFAULT, path)
    digest = hashlib.sha256(open(path, "rb").read()).hexdigest()
    open(path + ".sha256", "w").write(digest + "\n")
    # verify: parse every line and compare counts per table
    counts = {}
    for line in open(path, encoding="utf-8"):
        counts[json.loads(line)["table"]] = counts.get(json.loads(line)["table"], 0) + 1
    con = sqlite3.connect(mh.DB_DEFAULT)
    for table, c in counts.items():
        actual = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        assert c == actual, f"{table}: backup {c} != db {actual}"
    con.close()
    return {"path": path, "rows": n, "sha256": digest, "counts": counts}

if __name__ == "__main__":
    print(json.dumps(backup(sys.argv[1] if len(sys.argv) > 1 else "backups"), ensure_ascii=False))
