#!/usr/bin/env python3
"""Turso (libSQL) SQL-over-HTTP adapter with a sqlite3-like interface.

Stdlib only. Used only when EXMOS_TURSO_DATABASE_URL and
EXMOS_TURSO_AUTH_TOKEN are set; otherwise the local SQLite file is used
as before. Implements the subset of the sqlite3 DB-API that ExMOS code
uses: execute / executescript / commit / rollback / close, cursors with
fetchone / fetchall / rowcount / lastrowid, and rows accessible by both
index and column name (like sqlite3.Row).

Protocol: POST {base}/v2/pipeline (Hrana over HTTP v2).
Docs: https://docs.turso.tech/sdk/http/reference
Transactions: a write statement opens an implicit transaction (BEGIN is
sent in the same pipeline), commit()/rollback() close it. Explicit
BEGIN IMMEDIATE in application code is passed through. The baton keeps
the server-side connection (and transaction) across round trips.
"""
import base64, json, os, re, sqlite3, urllib.error, urllib.request

_WRITE_RE = re.compile(
    r"^\s*(INSERT|UPDATE|DELETE|REPLACE|CREATE|ALTER|DROP)\b", re.I)
_BEGIN_RE = re.compile(r"^\s*BEGIN\b", re.I)
_END_RE = re.compile(r"^\s*(COMMIT|END|ROLLBACK)\b", re.I)


def configured():
    return bool(os.environ.get("EXMOS_TURSO_DATABASE_URL")
                and os.environ.get("EXMOS_TURSO_AUTH_TOKEN"))


def _encode(value):
    if value is None:
        return {"type": "null"}
    if isinstance(value, bool):
        return {"type": "integer", "value": str(int(value))}
    if isinstance(value, int):
        return {"type": "integer", "value": str(value)}
    if isinstance(value, float):
        return {"type": "float", "value": value}
    if isinstance(value, (bytes, bytearray)):
        return {"type": "blob",
                "base64": base64.b64encode(bytes(value)).decode()}
    return {"type": "text", "value": str(value)}


def _decode(cell):
    t = cell.get("type")
    if t == "null":
        return None
    if t == "integer":
        return int(cell["value"])
    if t == "float":
        return float(cell["value"])
    if t == "blob":
        return base64.b64decode(cell.get("base64", ""))
    return cell.get("value")


class Row(tuple):
    """sqlite3.Row-like: index and column-name access, keys()."""
    def __new__(cls, cols, values):
        self = super().__new__(cls, values)
        self._cols = list(cols)
        return self

    def __getitem__(self, key):
        if isinstance(key, str):
            return super().__getitem__(self._cols.index(key))
        return super().__getitem__(key)

    def keys(self):
        return list(self._cols)


class Cursor:
    def __init__(self, cols, rows, rowcount, lastrowid):
        self._cols = cols
        self._rows = [Row(cols, r) for r in rows]
        self._pos = 0
        self.rowcount = rowcount
        self.lastrowid = lastrowid
        self.description = [(c, None, None, None, None, None, None)
                            for c in cols] or None

    def fetchone(self):
        if self._pos >= len(self._rows):
            return None
        row = self._rows[self._pos]
        self._pos += 1
        return row

    def fetchall(self):
        rows = self._rows[self._pos:]
        self._pos = len(self._rows)
        return rows

    def __iter__(self):
        return iter(self.fetchall())


class Connection:
    def __init__(self, url=None, token=None, transport=None, timeout=30):
        raw = url or os.environ.get("EXMOS_TURSO_DATABASE_URL", "")
        self.base = re.sub(r"^(libsql|turso)://", "https://", raw).rstrip("/")
        self.token = token or os.environ.get("EXMOS_TURSO_AUTH_TOKEN", "")
        if not self.base or not self.token:
            raise ValueError("Turso URL/token not configured")
        self.timeout = timeout
        self._transport = transport or self._http_transport
        self._baton = None
        self._in_txn = False
        self.row_factory = None  # accepted for sqlite3 compatibility

    # -- transport -----------------------------------------------------
    def _http_transport(self, payload):
        req = urllib.request.Request(
            self.base + "/v2/pipeline",
            data=json.dumps(payload).encode(),
            headers={"Authorization": f"Bearer {self.token}",
                     "Content-Type": "application/json"},
            method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return json.loads(resp.read())
        except urllib.error.HTTPError as e:
            raise sqlite3.OperationalError(
                f"Turso HTTP {e.code}: {e.read()[:200]!r}") from e
        except urllib.error.URLError as e:
            raise sqlite3.OperationalError(f"Turso unreachable: {e}") from e

    def _pipeline(self, statements):
        """statements: list of (sql, params). Returns list of results."""
        requests = []
        for sql, params in statements:
            stmt = {"sql": sql}
            if params:
                if isinstance(params, dict):
                    stmt["named_args"] = [
                        {"name": k, "value": _encode(v)}
                        for k, v in params.items()]
                else:
                    stmt["args"] = [_encode(v) for v in params]
            requests.append({"type": "execute", "stmt": stmt})
        payload = {"requests": requests}
        if self._baton:
            payload["baton"] = self._baton
        data = self._transport(payload)
        self._baton = data.get("baton")
        out = []
        for item in data.get("results", []):
            if item.get("type") == "error":
                err = item.get("error", {})
                msg = err.get("message", "Turso error")
                if "constraint" in msg.lower() or "unique" in msg.lower():
                    raise sqlite3.IntegrityError(msg)
                raise sqlite3.OperationalError(msg)
            out.append(item["response"]["result"])
        return out

    # -- DB-API subset --------------------------------------------------
    def execute(self, sql, params=()):
        statements = []
        if _BEGIN_RE.match(sql):
            self._in_txn = True
        elif _END_RE.match(sql):
            self._in_txn = False
        elif _WRITE_RE.match(sql) and not self._in_txn:
            statements.append(("BEGIN", ()))
            self._in_txn = True
        statements.append((sql, params))
        try:
            results = self._pipeline(statements)
        except Exception:
            if len(statements) > 1:  # implicit BEGIN may not have applied
                self._in_txn = False
            raise
        result = results[-1]
        cols = [c["name"] for c in result.get("cols", [])]
        rows = [[_decode(cell) for cell in row]
                for row in result.get("rows", [])]
        lastrowid = result.get("last_insert_rowid")
        return Cursor(cols, rows,
                      result.get("affected_row_count", -1),
                      int(lastrowid) if lastrowid is not None else None)

    def executescript(self, script):
        statements, buf = [], ""
        for line in script.splitlines(True):
            buf += line
            if sqlite3.complete_statement(buf):
                if buf.strip():
                    statements.append(buf.strip())
                buf = ""
        if buf.strip():
            statements.append(buf.strip())
        # DDL in one pipeline; sqlite3 executescript commits implicitly.
        if self._in_txn:
            self.commit()
        cur = None
        for sql in statements:
            cur = self.execute(sql)
        self.commit()
        return cur

    def commit(self):
        if self._in_txn:
            self._in_txn = False
            self._pipeline([("COMMIT", ())])

    def rollback(self):
        if self._in_txn:
            self._in_txn = False
            self._pipeline([("ROLLBACK", ())])

    def close(self):
        try:
            if self._in_txn:
                self.rollback()
            payload = {"requests": [{"type": "close"}]}
            if self._baton:
                payload["baton"] = self._baton
            self._transport(payload)
        except Exception:
            pass  # closing must not mask the real outcome
        self._baton = None
