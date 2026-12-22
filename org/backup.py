#!/usr/bin/env python3
"""Memory Hub backup: JSONL export + SHA-256 + restore verification.

Usage: python3 org/backup.py <backup_dir>
Writes exmos_backup_<date>.jsonl and .sha256, then verifies the export
parses and row counts match the source DB. Backup files stay out of Git.
"""
import hashlib, hmac, json, os, secrets, sqlite3, sys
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
    result={"path": path, "rows": n, "sha256": digest, "counts": counts}
    passphrase=os.environ.get("EXMOS_BACKUP_PASSPHRASE","")
    if passphrase:
        enc_path=path+".enc"
        with open(enc_path,"wb") as f:
            f.write(encrypt_bytes(open(path,"rb").read(),passphrase))
        os.remove(path); os.remove(path+".sha256")
        result.update({"path": enc_path, "encrypted": True})
    return result

if __name__ == "__main__":
    print(json.dumps(backup(sys.argv[1] if len(sys.argv) > 1 else "backups"), ensure_ascii=False))
