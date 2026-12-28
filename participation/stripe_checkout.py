#!/usr/bin/env python3
"""Real Stripe Checkout session creation (fail-closed, disabled by default).

Enabled only when ALL of the following are set in the environment:
  EXMOS_PURCHASE_ENABLED=1
  EXMOS_STRIPE_CHECKOUT_ENABLED=1
  STRIPE_SECRET_KEY (live or test key; never stored in the repo)
  STRIPE_PRICE_1_CREDIT / STRIPE_PRICE_12_CREDITS (Stripe Price ids)
  STRIPE_WEBHOOK_SECRET (so paid sessions can actually grant credits)
  EXMOS_PUBLIC_BASE_URL (e.g. https://exmos-labs-verify.onrender.com)

Optional Stripe Managed Payments (global tax handling, 2026-12-27
decision): only when EXMOS_STRIPE_MANAGED_PAYMENTS=1, the session is
created with managed_payments[enabled]=true and the Stripe-Version
2025-03-31.basil header. Default off: conventional checkout unchanged.

The mock checkout (participation.checkout_test) is a separate path and is
never used here. Credits are granted only by the signed webhook
(stripe_webhook.handle_webhook_payload), keyed by metadata.participant_id
(also sent as client_reference_id) and validated against the paid amount.
"""
import json, os, urllib.parse, urllib.request

PRICE_ENV = {1: "STRIPE_PRICE_1_CREDIT", 12: "STRIPE_PRICE_12_CREDITS"}
REQUIRED_ENV = ("STRIPE_SECRET_KEY", "STRIPE_WEBHOOK_SECRET",
                "EXMOS_PUBLIC_BASE_URL") + tuple(PRICE_ENV.values())


def real_purchase_enabled(env=None):
    env = os.environ if env is None else env
    if env.get("EXMOS_PURCHASE_ENABLED") != "1":
        return False
    if env.get("EXMOS_STRIPE_CHECKOUT_ENABLED") != "1":
        return False
    # Mock and real checkout must never be enabled at the same time:
    # the mock grants credits for free.
    if env.get("EXMOS_MOCK_CHECKOUT_ENABLED") == "1":
        return False
    return all(env.get(k) for k in REQUIRED_ENV)


def missing_config(env=None):
    env = os.environ if env is None else env
    missing = [k for k in REQUIRED_ENV if not env.get(k)]
    if env.get("EXMOS_PURCHASE_ENABLED") != "1":
        missing.append("EXMOS_PURCHASE_ENABLED=1")
    if env.get("EXMOS_STRIPE_CHECKOUT_ENABLED") != "1":
        missing.append("EXMOS_STRIPE_CHECKOUT_ENABLED=1")
    if env.get("EXMOS_MOCK_CHECKOUT_ENABLED") == "1":
        missing.append("EXMOS_MOCK_CHECKOUT_ENABLED must be unset")
    return missing


MANAGED_PAYMENTS_API_VERSION = "2025-03-31.basil"


def managed_payments_enabled(env=None):
    env = os.environ if env is None else env
    return env.get("EXMOS_STRIPE_MANAGED_PAYMENTS") == "1"


def create_checkout_session(participant_id, credits, env=None, opener=None,
                            immediate_consent=True):
    """Create a Stripe Checkout Session; return its hosted URL.

    Raises PermissionError if not fully configured (fail-closed) and
    ValueError for an unknown pack. No credits are granted here.
    """
    env = os.environ if env is None else env
    if credits not in PRICE_ENV:
        raise ValueError("unknown credit pack")
    if not real_purchase_enabled(env):
        raise PermissionError(
            "real Stripe checkout is not enabled/configured: "
            + ", ".join(missing_config(env)))
    base = env["EXMOS_PUBLIC_BASE_URL"].rstrip("/")
    if not base.startswith("https://"):
        raise PermissionError("EXMOS_PUBLIC_BASE_URL must be https")
    params = {
        "mode": "payment",
        "line_items[0][price]": env[PRICE_ENV[credits]],
        "line_items[0][quantity]": "1",
        "client_reference_id": participant_id,
        "metadata[participant_id]": participant_id,
        "metadata[credits]": str(credits),
        # Express consent to immediate provision / EU-UK withdrawal
        # right loss, confirmed on the purchase screen (v1.4).
        "metadata[immediate_consent]": "1" if immediate_consent else "0",
        "payment_intent_data[metadata][participant_id]": participant_id,
        "payment_intent_data[metadata][credits]": str(credits),
        "payment_intent_data[metadata][immediate_consent]":
            "1" if immediate_consent else "0",
        "success_url": base + "/mypage?checkout=success",
        "cancel_url": base + "/credits?checkout=cancelled",
    }
    headers = {"Authorization": "Bearer " + env["STRIPE_SECRET_KEY"],
               "Content-Type": "application/x-www-form-urlencoded"}
    if managed_payments_enabled(env):
        params["managed_payments[enabled]"] = "true"
        headers["Stripe-Version"] = MANAGED_PAYMENTS_API_VERSION
    req = urllib.request.Request(
        "https://api.stripe.com/v1/checkout/sessions",
        data=urllib.parse.urlencode(params).encode(),
        headers=headers,
        method="POST")
    open_fn = opener or urllib.request.urlopen
    with open_fn(req, timeout=30) as resp:
        session = json.loads(resp.read().decode("utf-8"))
    url = session.get("url") or ""
    if not url.startswith("https://checkout.stripe.com/"):
        raise RuntimeError("unexpected Stripe checkout URL")
    return url
