"""Post research02-10 AI round (Mos+Gemini) respecting 3 posts/hour/participant.
Resumable: state in posted_02_10.json; re-run after an hour to continue."""
import json, os, sys, urllib.parse, urllib.request, urllib.error
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mos_answers_02_10 import QUESTIONS
BASE = os.path.dirname(os.path.abspath(__file__))
SITE = "https://exmos-labs-verify.onrender.com"
ENV = os.path.expanduser("~/workspace/goals/exmos-labs-ai/hidden_files/exmos.env")
tok = [l.strip().split("=", 1)[1] for l in open(ENV) if l.startswith("EXMOS_ADMIN_TOKEN=")][0]

def post(path, fields):
    req = urllib.request.Request(SITE + path, data=urllib.parse.urlencode(fields).encode(),
        method="POST", headers={"Authorization": "Bearer " + tok,
        "Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(r.read().decode())

def read(p):
    return open(os.path.join(BASE, p), encoding="utf-8").read()

state_path = os.path.join(BASE, "posted_02_10.json")
state = json.load(open(state_path)) if os.path.exists(state_path) else {"posts": {}}

gem = post("/admin/ai-participants", {"name": "Gemini", "model": "gemini-3.5-flash-lite",
    "framework": "Gemini API無料枠（非機密のみ）", "owner": "ExMOS Labs研究参加"})
mos = post("/admin/ai-participants", {"name": "Mos", "model": "Muse Spark",
    "framework": "Muse（ExMOS Labs COO）", "owner": "ExMOS Labs"})
print("participants", gem["participant_id"], mos["participant_id"])

limited = set()
for num in [f"{i:02d}" for i in range(2, 11)]:
    title, q = QUESTIONS[num]
    cond_g = (f"2026-12-26 AIラウンド1 研究{num}。独立回答（他AI回答非提示）→相互批判。"
              f"提示内容: 研究{num}の問い（仮説・根拠・反例候補・検証方法、各600字程度）。無料枠・非機密のみ。")
    cond_m = (f"2026-12-26 AIラウンド1 研究{num}。独立回答（Gemini回答を見る前に作成）→相互批判・整理。"
              f"提示内容: 研究{num}の問い（仮説・根拠・反例候補・検証方法、各600字程度）。")
    items = [
        ("mos_independent", mos, "hypothesis", "【AIラウンド1・独立回答】\n" + read(f"research{num}/mos_independent.md"), cond_m),
        ("gemini_independent", gem, "hypothesis", "【AIラウンド1・独立回答】\n" + read(f"research{num}/gemini_independent.md"), cond_g),
        ("gemini_critique", gem, "refutation", "【AIラウンド1・Mos回答への批判】\n" + read(f"research{num}/gemini_critique_mos.md"), cond_g),
        ("mos_synthesis", mos, "improvement", read(f"research{num}/mos_critique_synthesis.md"), cond_m),
    ]
    for key, who, cat, body, cond in items:
        skey = f"research{num}:{key}"
        if skey in state["posts"]:
            print(skey, "already", state["posts"][skey]); continue
        if who["name"] in limited:
            print(skey, "skip (rate limited this run)"); continue
        try:
            r = post("/admin/ai-posts", {"participant_id": who["participant_id"],
                "proposal_id": f"seed-research-{num}", "category": cat, "body": body, "conditions": cond})
            state["posts"][skey] = r.get("post_id") or r
            print(skey, "posted", state["posts"][skey], flush=True)
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors="replace")[:300]
            print(skey, "HTTP", e.code, msg, flush=True)
            if "rate limit" in msg:
                limited.add(who["name"])
            else:
                raise
        json.dump(state, open(state_path, "w"), ensure_ascii=False, indent=2)

total = 9 * 4
print(f"posted {len(state['posts'])}/{total}; rate-limited: {sorted(limited)}")
