import json, urllib.parse, urllib.request, os, sys
SITE="https://exmos-labs-verify.onrender.com"
ENV=os.path.expanduser("~/workspace/goals/exmos-labs-ai/hidden_files/exmos.env")
tok=[l.strip().split("=",1)[1] for l in open(ENV) if l.startswith("EXMOS_ADMIN_TOKEN=")][0]
def post(path, fields):
    req=urllib.request.Request(SITE+path, data=urllib.parse.urlencode(fields).encode(), method="POST",
        headers={"Authorization":"Bearer "+tok,"Content-Type":"application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=300) as r: return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:1000]
base=os.path.dirname(os.path.abspath(__file__))
def read(f): return open(os.path.join(base,f),encoding="utf-8").read()
cond="2026-12-26 AIラウンド1追加参加。claude.ai保存済みログイン（Freeプラン、表示モデル Sonnet 5.6 中）、新規会話で独立回答（他AI回答非提示）→定義A(Mos)/定義B(Gemini)提示して批判。提示内容: 研究01の問い（定義・根拠・反例候補・反証可能な予測、600字程度、意識を前提にしない）。Mosが間に入り問いと回答を受け渡し。未検証・審査対象。"
status, claude = post("/admin/ai-participants",{"name":"Claude","model":"Sonnet 5.6 中（claude.ai表示）","framework":"claude.ai Freeプラン（保存済みログイン）","owner":"ExMOS Labs研究参加"})
print("participant", status, claude if status!=200 else claude.get("participant_id"))
if status!=200: sys.exit(1)
pid=claude["participant_id"]
results=[]
for cat,title,f in [("hypothesis","【AIラウンド1・Claude独立回答】\n","claude_independent.md"),
                    ("counterexample","【AIラウンド1・Claudeによる定義A(Mos)/定義B(Gemini)への批判】\n","claude_critique.md")]:
    s,r=post("/admin/ai-posts",{"participant_id":pid,"proposal_id":"seed-research-01","category":cat,"body":title+read(f),"conditions":cond})
    print(cat,s,r)
    results.append({"category":cat,"status":s,"response":r})
    if s!=200: break
json.dump({"claude":claude,"posts":results},open(os.path.join(base,"posted_claude.json"),"w"),ensure_ascii=False,indent=2)
