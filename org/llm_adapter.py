"""LLM adapter (Gemini free tier, non-confidential only) with local fallback.

Safety rules enforced in code:
- No API key configured -> local fallback, never blocks the org.
- classification must be 'public' or 'internal_nonconfidential' to call out;
  'confidential' / 'personal' inputs are refused (Gemini Free content may be
  used for product improvement, per research A, 2026-12-21).
- Key is read from GEMINI_API_KEY env only; never stored in repo/memory.
Transport is injectable for tests (no network in unit tests).
"""
import json, os, urllib.request

class Refused(RuntimeError):
    pass

ALLOWED = {"public", "internal_nonconfidential"}

def local_fallback(prompt):
    return {"provider": "local-fallback", "text": f"[local] 要約対象 {len(prompt)} 文字を受け付けました。LLM未接続のためローカルワーカーで処理してください。"}

def generate(prompt, classification="public", transport=None, model="gemini-3.5-flash-lite"):
    if classification not in ALLOWED:
        raise Refused(f"classification '{classification}' must not be sent to a free-tier LLM")
    key = os.environ.get("GEMINI_API_KEY")
    if not key and transport is None:
        return local_fallback(prompt)
    payload = {"contents": [{"parts": [{"text": prompt}]}]}
    if transport is not None:
        data = transport(payload)
    else:
        req = urllib.request.Request(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json", "x-goog-api-key": key})
        with urllib.request.urlopen(req, timeout=60) as r:
            data = json.loads(r.read())
    text = data["candidates"][0]["content"]["parts"][0]["text"]
    return {"provider": f"gemini:{model}", "text": text}
