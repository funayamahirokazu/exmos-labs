#!/usr/bin/env python3
"""Stripe webhook handler: grant credits on checkout.session.completed.
Idempotent by payment id. Signature verification follows Stripe's scheme
(HMAC-SHA256 over "<timestamp>.<payload>") using STRIPE_WEBHOOK_SECRET.
Test mode only until legal/security review and human approval.
"""
import hashlib, hmac, json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import participation as P
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "memory_hub"))
import memory_hub as mh

PRICE_TO_CREDITS = {500: 1, 5000: 12}

def verify_signature(payload: bytes, header: str, secret: str, tolerance=300):
    parts = dict(p.split("=", 1) for p in header.split(",") if "=" in p)
    ts, sig = parts.get("t", ""), parts.get("v1", "")
    if not ts or not sig: return False
    if abs(time.time() - int(ts)) > tolerance: return False
    expected = hmac.new(secret.encode(), f"{ts}.".encode() + payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, sig)

def handle_event(db, event):
    if event.get("type") != "checkout.session.completed":
        return {"handled": False, "reason": "ignored event type"}
    session = event["data"]["object"]
    if session.get("payment_status") != "paid":
        return {"handled": False, "reason": "not paid"}
    pid = (session.get("metadata") or {}).get("participant_id")
    credits = PRICE_TO_CREDITS.get(session.get("amount_total"))
    if not pid or not credits:
        return {"handled": False, "reason": "missing participant or unknown amount"}
    P.init(db); con = mh.connect(db)
    existing = con.execute("SELECT id FROM payments WHERE id=?", (session["id"],)).fetchone()
    if existing:
        con.close(); return {"handled": True, "duplicate": True}
    con.execute("INSERT INTO payments VALUES (?,?,?,?,?,?,?)",
                (session["id"], pid, credits, session["amount_total"], "stripe", "paid", P.now()))
    from datetime import datetime, timezone, timedelta
    expires = (datetime.now(timezone.utc) + timedelta(days=180)).isoformat()
    ledger_id=P.uid()
    con.execute("INSERT INTO credit_ledger VALUES (?,?,?,?,?,?)",
                (ledger_id, pid, credits, f"stripe:{session['id']}", expires, P.now()))
    P._insert_lot(con,pid,"purchase",credits,expires,"purchase",session["id"],ledger_id)
    con.commit(); con.close()
    return {"handled": True, "participant_id": pid, "credits": credits,
            "balance": P.balance(db, pid)}
