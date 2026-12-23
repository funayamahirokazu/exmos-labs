#!/usr/bin/env python3
"""Full-DB backup: JSONL export of ALL tables + SHA-256 + restore check.

The Memory Hub DB file also holds the participation tables
(participants, credit_ledger/lots, proposals, discussion_posts, ...),
so a backup that only exports the 5 memory tables silently loses
accounts, credits and posts. This module therefore discovers every
user table in the DB (sqlite_master) and exports schema + rows.

Sensitive-data handling (fail-safe):
- password hashes and participant PII are needed for a real restore,
  so they ARE included -- but only inside an encrypted backup.
  If sensitive data is present and EXMOS_BACKUP_PASSPHRASE is unset,
  backup() refuses instead of writing plaintext.
- Short-lived credential tables (sessions, oauth_states,
  password_resets, auth_attempts) are listed in the backup metadata
  with their source row counts, but their rows are NOT exported:
  restoring live session/reset tokens would resurrect credentials,
  and users simply log in again after a restore.

Usage: python3 org/backup.py <backup_dir>
Writes exmos_backup_<date>.jsonl.gz (+ .sha256), or .jsonl.gz.enc when
gzip compression (attachment bodies included) is always applied before
encryption; older uncompressed backups remain readable.
EXMOS_BACKUP_PASSPHRASE is set, then verifies the export parses,
row counts match the source DB, and a restore into a temp DB
reproduces the same counts. Backup files stay out of Git.
Restore: restore_backup(path, dest_db) -- dest must be a new/empty
DB; existing data is never overwritten or deleted.
"""
import base64, gzip, hashlib, hmac, json, os, re, secrets, sqlite3, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "memory_hub"))
import memory_hub as mh


# Optional passphrase encryption using only the standard library:
# PBKDF2-HMAC-SHA256 key derivation, HMAC-SHA256 counter-mode keystream,
# encrypt-then-MAC. Format: magic | salt(16) | nonce(16) | mac(32) | ct.
# Prefer a vetted tool (age/GPG) for production; this keeps the
# zero-dependency property for the test environment.
_MAGIC=b"EXMOSBK1"
def _keys(passphrase,salt):
    material=hashlib.pbkdf2_hmac("sha256",passphrase.encode(),salt,600_000,dklen=64)
    return material[:32],material[32:]
def _keystream(key,nonce,length):
    out=b""; counter=0
    while len(out)<length:
        out+=hmac.new(key,nonce+counter.to_bytes(8,"big"),hashlib.sha256).digest()
        counter+=1
    return out[:length]
def encrypt_bytes(data,passphrase):
    salt=secrets.token_bytes(16); nonce=secrets.token_bytes(16)
    enc_key,mac_key=_keys(passphrase,salt)
    ct=bytes(a^b for a,b in zip(data,_keystream(enc_key,nonce,len(data))))
    mac=hmac.new(mac_key,_MAGIC+salt+nonce+ct,hashlib.sha256).digest()
    return _MAGIC+salt+nonce+mac+ct
def decrypt_bytes(blob,passphrase):
    if not blob.startswith(_MAGIC): raise ValueError("not an ExMOS encrypted backup")
    salt,nonce,mac,ct=blob[8:24],blob[24:40],blob[40:72],blob[72:]
    enc_key,mac_key=_keys(passphrase,salt)
    expected=hmac.new(mac_key,_MAGIC+salt+nonce+ct,hashlib.sha256).digest()
    if not hmac.compare_digest(mac,expected):
        raise ValueError("backup authentication failed (wrong passphrase or tampered)")
    return bytes(a^b for a,b in zip(ct,_keystream(enc_key,nonce,len(ct))))

FORMAT_VERSION = 2
# Rows never exported (schema + source count only): live credentials.
EPHEMERAL_TABLES = {"sessions", "oauth_states", "password_resets", "auth_attempts"}
# Presence of rows/values here forces encryption (PII / credentials).
SENSITIVE_TABLES = {"participants", "external_identities"}
SENSITIVE_COLUMNS = {("participants", "password_hash")}
_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

def _qident(name):
    if not _IDENT.match(name or ""):
        raise ValueError(f"unsafe identifier in backup: {name!r}")
    return '"' + name + '"'

def _encode(value):
    if isinstance(value, (bytes, bytearray)):
        return {"__bytes_b64__": base64.b64encode(bytes(value)).decode()}
    return value

def _decode(value):
    if isinstance(value, dict) and set(value) == {"__bytes_b64__"}:
        return base64.b64decode(value["__bytes_b64__"])
    return value

def _discover(con):
    """All user tables with schema SQL, columns, and indexes."""
    tables = {}
    for name, sql in con.execute(
            "SELECT name, sql FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name"):
        cols = [r[1] for r in con.execute(f"PRAGMA table_info({_qident(name)})")]
        tables[name] = {"sql": sql, "columns": cols}
    indexes = [sql for (sql,) in con.execute(
        "SELECT sql FROM sqlite_master WHERE type='index' AND sql IS NOT NULL "
        "ORDER BY name")]
    return tables, indexes

def _source_db(db=None):
    return db or os.environ.get("EXMOS_DB") or mh.DB_DEFAULT

def build_backup(db=None):
    """Return (jsonl_bytes, meta). Reads via mh.connect so the Turso
    remote DB and a local SQLite file both work."""
    db = _source_db(db)
    con = mh.connect(db)
    try:
        tables, indexes = _discover(con)
        lines, counts, excluded, sensitive = [], {}, {}, False
        attachment_bytes = 0
        for name in sorted(tables):
            total = con.execute(f"SELECT COUNT(*) FROM {_qident(name)}").fetchone()[0]
            if name in EPHEMERAL_TABLES:
                counts[name] = 0
                if total:
                    excluded[name] = total
                continue
            rows = [dict(r) for r in con.execute(f"SELECT * FROM {_qident(name)}")]
            counts[name] = len(rows)
            assert len(rows) == total, f"{name}: read {len(rows)} != count {total}"
            if rows and name in SENSITIVE_TABLES:
                sensitive = True
            for row in rows:
                if name == "attachments" and isinstance(row.get("data"), (bytes, bytearray)):
                    attachment_bytes += len(row["data"])
                for (t, c) in SENSITIVE_COLUMNS:
                    if t == name and row.get(c):
                        sensitive = True
                lines.append(json.dumps(
                    {"table": name, "row": {k: _encode(v) for k, v in row.items()}},
                    ensure_ascii=False))
    finally:
        con.close()
    meta = {"format": FORMAT_VERSION, "created_at": mh.now(), "source_db": str(db),
            "tables": tables, "indexes": indexes, "counts": counts,
            "excluded_ephemeral_rows": excluded, "contains_sensitive": sensitive,
            "attachment_count": counts.get("attachments", 0),
            "attachment_bytes": attachment_bytes}
    head = json.dumps({"table": "__meta__", "row": meta}, ensure_ascii=False)
    return ("\n".join([head] + lines) + "\n").encode("utf-8"), meta

def parse_backup(data):
    """Parse JSONL bytes -> (meta, {table: [rows]}). Old v1 backups
    (no meta line) parse with meta=None."""
    meta, rows_by_table = None, {}
    for line in data.decode("utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        if rec["table"] == "__meta__":
            meta = rec["row"]
        else:
            rows_by_table.setdefault(rec["table"], []).append(
                {k: _decode(v) for k, v in rec["row"].items()})
    return meta, rows_by_table

def _read_backup_file(path, passphrase=None):
    with open(path, "rb") as f:
        blob = f.read()
    if blob.startswith(_MAGIC):
        passphrase = passphrase or os.environ.get("EXMOS_BACKUP_PASSPHRASE", "")
        if not passphrase:
            raise ValueError("encrypted backup: passphrase required "
                             "(EXMOS_BACKUP_PASSPHRASE)")
        blob = decrypt_bytes(blob, passphrase)
    if blob[:2] == b"\x1f\x8b":  # gzip (current format)
        return gzip.decompress(blob)
    return blob  # older uncompressed backups

def verify_backup(path, passphrase=None):
    """Parse + count-check a backup file against its own metadata."""
    meta, rows_by_table = parse_backup(_read_backup_file(path, passphrase))
    counts = {t: len(rows_by_table.get(t, [])) for t in (meta or {}).get("counts", {})}
    for t, rows in rows_by_table.items():
        counts.setdefault(t, len(rows))
    if meta:
        for table, expected in meta["counts"].items():
            assert counts.get(table, 0) == expected, \
                f"{table}: backup {counts.get(table, 0)} != meta {expected}"
        unknown = set(rows_by_table) - set(meta["tables"])
        assert not unknown, f"rows for tables missing from schema: {sorted(unknown)}"
    return {"meta": meta, "counts": counts, "rows": sum(counts.values())}

def restore_backup(path, dest_db, passphrase=None):
    """Restore into a NEW local SQLite DB. Refuses a destination that
    already has user tables, so existing data is never overwritten."""
    meta, rows_by_table = parse_backup(_read_backup_file(path, passphrase))
    if not meta or meta.get("format") != FORMAT_VERSION:
        raise ValueError("restore requires a format v2 backup (with schema metadata)")
    if os.path.exists(dest_db) and os.path.getsize(dest_db) > 0:
        probe = sqlite3.connect(dest_db)
        try:
            existing = [r[0] for r in probe.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name NOT LIKE 'sqlite_%'")]
        finally:
            probe.close()
        if existing:
            raise ValueError(f"restore destination already has tables {existing}; "
                             "refusing to overwrite")
    con = sqlite3.connect(dest_db)
    try:
        con.execute("PRAGMA foreign_keys=OFF")  # insert order is alphabetical
        for name in sorted(meta["tables"]):
            sql = meta["tables"][name]["sql"] or ""
            if not re.match(r"(?is)^CREATE TABLE\s+(IF NOT EXISTS\s+)?[\"'\[]?"
                            + re.escape(name) + r"\b", sql.strip()):
                raise ValueError(f"unexpected schema SQL for table {name!r}")
            con.execute(sql)
        for name in sorted(rows_by_table):
            cols = meta["tables"][name]["columns"]
            for row in rows_by_table[name]:
                if not set(row) <= set(cols):
                    raise ValueError(f"{name}: unknown columns {sorted(set(row)-set(cols))}")
                keys = [c for c in cols if c in row]
                con.execute(
                    f"INSERT INTO {_qident(name)} ({','.join(_qident(c) for c in keys)}) "
                    f"VALUES ({','.join('?'*len(keys))})", [row[c] for c in keys])
        for sql in meta.get("indexes", []):
            if not re.match(r"(?is)^CREATE (UNIQUE )?INDEX\b", sql.strip()):
                raise ValueError("unexpected index SQL in backup")
            con.execute(sql)
        con.commit()
        counts = {t: con.execute(f"SELECT COUNT(*) FROM {_qident(t)}").fetchone()[0]
                  for t in meta["tables"]}
    finally:
        con.close()
    for table, expected in meta["counts"].items():
        assert counts[table] == expected, \
            f"restore {table}: {counts[table]} != backup {expected}"
    return {"path": dest_db, "counts": counts,
            "excluded_ephemeral_rows": meta.get("excluded_ephemeral_rows", {})}

def _write_private(path, data):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    os.chmod(path, 0o600)

def backup(backup_dir, db=None):
    os.makedirs(backup_dir, exist_ok=True)
    data, meta = build_backup(db)
    passphrase = os.environ.get("EXMOS_BACKUP_PASSPHRASE", "")
    if meta["contains_sensitive"] and not passphrase:
        raise ValueError(
            "backup contains participant data / password hashes; refusing "
            "plaintext backup. Set EXMOS_BACKUP_PASSPHRASE to encrypt it.")
    stamp = mh.now()[:10]
    path = os.path.join(backup_dir, f"exmos_backup_{stamp}.jsonl.gz")
    digest = hashlib.sha256(data).hexdigest()
    # Compress first (attachment bodies included), then encrypt.
    compressed = gzip.compress(data, compresslevel=9, mtime=0)
    encrypted = bool(passphrase)
    if encrypted:
        path += ".enc"
        _write_private(path, encrypt_bytes(compressed, passphrase))
    else:
        _write_private(path, compressed)
        _write_private(path + ".sha256", (digest + "\n").encode())
    # Verify what landed on disk: parse, counts vs meta, and a real
    # restore into a throwaway DB reproducing the same counts.
    checked = verify_backup(path, passphrase or None)
    with tempfile.TemporaryDirectory() as td:
        restored = restore_backup(path, os.path.join(td, "restore.db"),
                                  passphrase or None)
    assert restored["counts"] == meta["counts"]
    return {"path": path, "rows": checked["rows"], "sha256": digest,
            "raw_bytes": len(data), "compressed_bytes": len(compressed),
            "file_bytes": os.path.getsize(path),
            "attachment_count": meta.get("attachment_count", 0),
            "attachment_bytes": meta.get("attachment_bytes", 0),
            "counts": meta["counts"], "encrypted": encrypted,
            "excluded_ephemeral_rows": meta["excluded_ephemeral_rows"]}

def fetch_remote_backup(base_url, backup_dir, admin_token=None,
                        passphrase=None):
    """Fetch an encrypted backup from the running site's admin endpoint.

    Preferred over direct Turso access for the weekly backup: it does
    not depend on a locally held Turso token staying valid across
    rotations. The site encrypts with our passphrase before sending,
    so participant data never travels or lands in plaintext. The
    downloaded file is verified (parse + counts) and restore-checked
    into a throwaway DB before success is reported.
    """
    import urllib.request
    admin_token = admin_token or os.environ.get("EXMOS_ADMIN_TOKEN", "")
    passphrase = passphrase or os.environ.get("EXMOS_BACKUP_PASSPHRASE", "")
    if not admin_token:
        raise ValueError("EXMOS_ADMIN_TOKEN is required")
    if len(passphrase) < 16:
        raise ValueError("EXMOS_BACKUP_PASSPHRASE (16+ chars) is required")
    req = urllib.request.Request(
        base_url.rstrip("/") + "/admin/backup-export", data=b"",
        method="POST",
        headers={"Authorization": "Bearer " + admin_token,
                 "X-Backup-Passphrase": passphrase})
    with urllib.request.urlopen(req, timeout=300) as resp:
        blob = resp.read()
    if not blob.startswith(_MAGIC):
        raise ValueError("remote backup is not in encrypted ExMOS format")
    os.makedirs(backup_dir, exist_ok=True)
    stamp = mh.now()[:10]
    path = os.path.join(backup_dir, f"exmos_backup_{stamp}.jsonl.gz.enc")
    _write_private(path, blob)
    checked = verify_backup(path, passphrase)
    with tempfile.TemporaryDirectory() as td:
        restored = restore_backup(path, os.path.join(td, "restore.db"),
                                  passphrase)
    assert restored["counts"] == checked["meta"]["counts"]
    return {"path": path, "rows": checked["rows"],
            "file_bytes": os.path.getsize(path),
            "counts": checked["meta"]["counts"], "encrypted": True,
            "excluded_ephemeral_rows":
                checked["meta"].get("excluded_ephemeral_rows", {})}


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--remote":
        # python3 org/backup.py --remote <base_url> <backup_dir>
        print(json.dumps(fetch_remote_backup(
            sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "backups"),
            ensure_ascii=False))
    else:
        print(json.dumps(backup(sys.argv[1] if len(sys.argv) > 1 else "backups"),
                         ensure_ascii=False))
