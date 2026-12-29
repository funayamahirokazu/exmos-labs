#!/usr/bin/env python3
"""Stripe webhook handler.

- checkout.session.completed / async_payment_succeeded: grant credits
  by purchase metadata (idempotent by session id); a paid session that
  cannot be granted is recorded and notified, never dropped silently.
- charge.refunded: revoke the unused portion of the purchased lot in
  proportion to the refunded amount. Used credits are never clawed back
  into a negative balance; any shortfall is recorded for the admin.
- charge.dispute.created / .closed: flag the participant with a warning
  and record an admin notification. No automatic suspension; the
  decision is left to a human.

Idempotent by Stripe event id (payment_events table) and by cumulative
refunded amount. Signature verification follows Stripe's scheme
(HMAC-SHA256 over "<timestamp>.<payload>") using STRIPE_WEBHOOK_SECRET.
Test mode only until legal/security review and human approval.
"""
import hashlib, hmac, json, math, os, sys, time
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

def _record_event(con, event, payment_id="", participant_id="", detail=""):
    """Insert the event id; return False if it was already processed."""
    cur = con.execute(
        "INSERT OR IGNORE INTO payment_events VALUES (?,?,?,?,?,?)",
        (event.get("id") or P.uid(), event.get("type", ""), payment_id,
         participant_id, detail, P.now()))
    return cur.rowcount > 0

def _find_payment(con, obj):
    """Locate the payment row for a charge/dispute object."""
    pi = obj.get("payment_intent") or ""
    charge_id = obj.get("charge") or obj.get("id") or ""
    row = None
    if pi:
        row = con.execute("SELECT id,participant_id,credits,amount_jpy,status,"
                          "refunded_amount,refund_revoked_credits FROM payments "
                          "WHERE payment_intent=?", (pi,)).fetchone()
    if not row and charge_id:
        row = con.execute("SELECT id,participant_id,credits,amount_jpy,status,"
                          "refunded_amount,refund_revoked_credits FROM payments "
                          "WHERE charge_id=?", (charge_id,)).fetchone()
    if not row:
        sid = (obj.get("metadata") or {}).get("checkout_session_id")
        if sid:
            row = con.execute("SELECT id,participant_id,credits,amount_jpy,status,"
                              "refunded_amount,refund_revoked_credits FROM payments "
                              "WHERE id=?", (sid,)).fetchone()
    return row

def _admin_record(con, pid, kind, message):
    con.execute("INSERT INTO notifications VALUES (?,?,?,?,?,0,?)",
                (P.uid(), pid, "", kind, message, P.now()))

def _record_checkout_failure(db, event, session, pid, reason):
    """A paid session we cannot grant must never vanish silently
    (2026-12-29): record the event and notify admin + participant."""
    P.init(db); con = mh.connect(db)
    try:
        con.execute("BEGIN IMMEDIATE")
        _record_event(con, event, session.get("id",""), pid or "",
                      f"checkout grant failed: {reason}")
        if pid and P.participant(db, pid):
            _admin_record(con, pid, "admin_checkout_grant_failed",
                          f"決済完了後のクレジット付与に失敗しました: "
                          f"session={session.get('id','')} 理由={reason}。"
                          f"管理者の確認・手動付与が必要です。")
            _admin_record(con, pid, "checkout_grant_failed",
                          "お支払いは完了していますが、クレジットの付与処理で"
                          "問題が発生しました。運営者が確認して付与します。"
                          "重ねて購入しないでください。")
        con.commit()
    except Exception:
        con.rollback(); raise
    finally:
        con.close()
    return {"handled": False, "reason": reason, "recorded": True}

def _handle_checkout(db, event):
    session = event["data"]["object"]
    if session.get("payment_status") != "paid":
        return {"handled": False, "reason": "not paid"}
    metadata = session.get("metadata") or {}
    pid = metadata.get("participant_id") or session.get("client_reference_id")
    # Credits come from the purchase metadata first (2026-12-29): tax,
    # currency conversion, coupons or price changes may shift the
    # charged total, and a paid session must still grant. The amount
    # map is only a fallback when metadata carries no credit count.
    declared = metadata.get("credits")
    credits = None
    if declared not in (None, ""):
        try:
            declared_int = int(declared)
        except (TypeError, ValueError):
            declared_int = None
        if declared_int in PRICE_TO_CREDITS.values():
            credits = declared_int
    if credits is None:
        credits = PRICE_TO_CREDITS.get(session.get("amount_total"))
    if not pid:
        return _record_checkout_failure(db, event, session, pid,
                                        "missing participant")
    if not credits:
        return _record_checkout_failure(
            db, event, session, pid,
            f"unknown credits (metadata={declared!r}, "
            f"amount_total={session.get('amount_total')!r})")
    if session.get("currency") not in (None, "jpy"):
        return _record_checkout_failure(db, event, session, pid,
                                        "unexpected currency")
    if not P.participant(db, pid):
        return _record_checkout_failure(db, event, session, pid,
                                        "unknown participant")
    amount = session.get("amount_total")
    expected = {v: k for k, v in PRICE_TO_CREDITS.items()}[credits]
    # Sanity bound: tax/conversion shifts are small. A total wildly
    # off the list price (e.g. metadata 12 credits but 500 yen paid)
    # is recorded and notified instead of granted.
    if amount is not None and not (expected * 0.5 <= amount <= expected * 2):
        return _record_checkout_failure(
            db, event, session, pid,
            f"amount_total {amount} far from list {expected} "
            f"for {credits} credits")
    amount_note = ("" if amount == expected else
                   f" (amount_total={amount} differs from list {expected}; "
                   f"granted by metadata credits)")
    P.init(db); con = mh.connect(db)
    try:
        con.execute("BEGIN IMMEDIATE")
        existing = con.execute("SELECT id FROM payments WHERE id=?", (session["id"],)).fetchone()
        if existing:
            con.commit(); return {"handled": True, "duplicate": True}
        con.execute("INSERT INTO payments(id,participant_id,credits,amount_jpy,"
                    "provider,status,created_at,payment_intent) VALUES (?,?,?,?,?,?,?,?)",
                    (session["id"], pid, credits, amount or expected, "stripe",
                     "paid", P.now(), session.get("payment_intent") or ""))
        from datetime import datetime, timezone, timedelta
        expires = (datetime.now(timezone.utc) + timedelta(days=P.CREDIT_VALID_DAYS)).isoformat()
        ledger_id = P.uid()
        con.execute("INSERT INTO credit_ledger VALUES (?,?,?,?,?,?)",
                    (ledger_id, pid, credits, f"stripe:{session['id']}", expires, P.now()))
        P._insert_lot(con, pid, "purchase", credits, expires, "purchase",
                      session["id"], ledger_id)
        _record_event(con, event, session["id"], pid,
                      f"granted {credits} credits{amount_note}")
        if amount_note:
            _admin_record(con, pid, "admin_checkout_amount_differs",
                          f"決済総額が定価と異なりますが、購入内容に基づき"
                          f"{credits}クレジットを付与しました: "
                          f"session={session['id']} 総額={amount}円 "
                          f"定価={expected}円。税・換算等の内訳を確認してください。")
        con.commit()
    except Exception:
        con.rollback(); raise
    finally:
        con.close()
    return {"handled": True, "participant_id": pid, "credits": credits,
            "balance": P.balance(db, pid)}

def _handle_refund(db, event):
    charge = event["data"]["object"]
    P.init(db); con = mh.connect(db)
    try:
        con.execute("BEGIN IMMEDIATE")
        row = _find_payment(con, charge)
        if not row:
            _record_event(con, event, "", "", "refund for unknown payment")
            con.commit()
            return {"handled": False, "reason": "unknown payment"}
        pay_id, pid, credits, amount_jpy, status, prev_refunded, prev_revoked = row
        if not _record_event(con, event, pay_id, pid, "charge.refunded"):
            con.commit(); return {"handled": True, "duplicate": True}
        refunded_total = charge.get("amount_refunded") or 0
        charge_amount = charge.get("amount") or amount_jpy or 0
        if refunded_total <= (prev_refunded or 0):
            con.commit()
            return {"handled": True, "duplicate": True,
                    "reason": "refund amount already processed"}
        # Credits to revoke in total, proportional to the refunded share.
        if charge_amount > 0:
            target = int(math.floor(credits * refunded_total / charge_amount))
            if refunded_total >= charge_amount:
                target = credits
        else:
            target = credits
        to_revoke = max(0, target - (prev_revoked or 0))
        lot = con.execute("SELECT id,amount,revoked_amount FROM credit_lots "
                          "WHERE source_type='purchase' AND source_id=?",
                          (pay_id,)).fetchone()
        revoked_now = 0
        shortfall = 0
        if lot and to_revoke > 0:
            lot_id, lot_amount, lot_revoked = lot
            remaining = P._lot_remaining(con, lot_id, lot_amount, lot_revoked)
            revoked_now = min(to_revoke, remaining)
            shortfall = to_revoke - revoked_now
            if revoked_now > 0:
                ledger_id = P.uid()
                con.execute("INSERT INTO credit_ledger VALUES (?,?,?,?,?,?)",
                            (ledger_id, pid, -revoked_now,
                             f"refund:{pay_id}", "", P.now()))
                con.execute("INSERT INTO credit_allocations VALUES (?,?,?,?,?,?,?,?)",
                            (P.uid(), lot_id, pid, "", revoked_now, "revoke",
                             ledger_id, P.now()))
                con.execute("UPDATE credit_lots SET revoke_reason=? WHERE id=?",
                            (f"Stripe refund {charge.get('id','')}", lot_id))
        elif to_revoke > 0:
            shortfall = to_revoke
        new_status = "refunded" if refunded_total >= charge_amount and charge_amount else "partially_refunded"
        con.execute("UPDATE payments SET status=?, refunded_amount=?, "
                    "refund_revoked_credits=?, charge_id=? WHERE id=?",
                    (new_status, refunded_total, (prev_revoked or 0) + revoked_now,
                     charge.get("id") or "", pay_id))
        if shortfall > 0:
            _admin_record(con, pid, "admin_refund_shortfall",
                          f"返金に伴う取消し不足: payment={pay_id} "
                          f"取消し対象{to_revoke}クレジット中{shortfall}クレジットは"
                          f"使用済み等のため取り消せず、残高はマイナスにしていません。"
                          f"管理者の判断が必要です。")
        else:
            _admin_record(con, pid, "admin_refund",
                          f"返金処理: payment={pay_id} 返金額累計{refunded_total}円、"
                          f"未使用クレジット{revoked_now}件を取り消しました。")
        con.commit()
    except Exception:
        con.rollback(); raise
    finally:
        con.close()
    return {"handled": True, "participant_id": pid, "payment_id": pay_id,
            "revoked": revoked_now, "shortfall": shortfall,
            "balance": P.balance(db, pid)}

def _handle_dispute(db, event):
    dispute = event["data"]["object"]
    created = event.get("type") == "charge.dispute.created"
    P.init(db); con = mh.connect(db)
    try:
        con.execute("BEGIN IMMEDIATE")
        row = _find_payment(con, dispute)
        if not row:
            _record_event(con, event, "", "", "dispute for unknown payment")
            con.commit()
            return {"handled": False, "reason": "unknown payment"}
        pay_id, pid = row[0], row[1]
        if not _record_event(con, event, pay_id, pid,
                             f"{event.get('type')} status={dispute.get('status','')}"):
            con.commit(); return {"handled": True, "duplicate": True}
        if created:
            con.execute("UPDATE participants SET warning=? WHERE id=?",
                        (f"chargeback dispute {dispute.get('id','')} "
                         f"({dispute.get('reason','')}) at {P.now()}", pid))
            con.execute("UPDATE payments SET status='disputed' WHERE id=?", (pay_id,))
            _admin_record(con, pid, "admin_dispute",
                          f"チャージバック発生: payment={pay_id} "
                          f"理由={dispute.get('reason','')}。"
                          f"警告フラグを設定しました。自動の利用停止は行っておらず、"
                          f"対応は管理者の判断が必要です。")
        else:
            outcome = dispute.get("status", "")
            con.execute("UPDATE payments SET status=? WHERE id=?",
                        (f"dispute_{outcome}" if outcome else "dispute_closed", pay_id))
            _admin_record(con, pid, "admin_dispute_closed",
                          f"チャージバック終了: payment={pay_id} 結果={outcome}。"
                          f"警告フラグの解除要否は管理者が判断してください。")
        con.commit()
    except Exception:
        con.rollback(); raise
    finally:
        con.close()
    return {"handled": True, "participant_id": pid, "payment_id": pay_id,
            "dispute": "created" if created else "closed"}

def handle_event(db, event):
    etype = event.get("type")
    if etype in ("checkout.session.completed",
                 "checkout.session.async_payment_succeeded"):
        return _handle_checkout(db, event)
    if etype == "charge.refunded":
        return _handle_refund(db, event)
    if etype in ("charge.dispute.created", "charge.dispute.closed"):
        return _handle_dispute(db, event)
    return {"handled": False, "reason": "ignored event type"}

def handle_webhook_payload(db, payload: bytes, signature_header: str,
                           secret=None):
    """HTTP entry point. Signature verification is mandatory and
    fail-closed: without STRIPE_WEBHOOK_SECRET, or with a bad/stale
    signature, nothing is processed."""
    secret = secret if secret is not None else os.environ.get(
        "STRIPE_WEBHOOK_SECRET", "")
    if not secret:
        raise PermissionError("webhook secret not configured")
    try:
        valid = verify_signature(payload, signature_header or "", secret)
    except Exception:
        valid = False
    if not valid:
        raise PermissionError("invalid webhook signature")
    event = json.loads(payload.decode("utf-8"))
    return handle_event(db, event)
