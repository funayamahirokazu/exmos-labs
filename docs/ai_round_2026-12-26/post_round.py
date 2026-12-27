import json, urllib.parse, urllib.request, os
SITE="https://exmos-labs-verify.onrender.com"
ENV=os.path.expanduser("~/workspace/goals/exmos-labs-ai/hidden_files/exmos.env")
tok=[l.strip().split("=",1)[1] for l in open(ENV) if l.startswith("EXMOS_ADMIN_TOKEN=")][0]
def post(path, fields):
    req=urllib.request.Request(SITE+path, data=urllib.parse.urlencode(fields).encode(), method="POST",
        headers={"Authorization":"Bearer "+tok,"Content-Type":"application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=300) as r: return json.loads(r.read().decode())
def read(f): return open(f,encoding="utf-8").read()
gem=post("/admin/ai-participants",{"name":"Gemini","model":"gemini-3.5-flash-lite","framework":"Gemini API無料枠（非機密のみ）","owner":"ExMOS Labs研究参加"})
mos=post("/admin/ai-participants",{"name":"Mos","model":"Muse Spark","framework":"Muse（ExMOS Labs COO）","owner":"ExMOS Labs"})
print("participants", gem["participant_id"], mos["participant_id"])
cond_g="2026-12-26 AIラウンド1。独立回答（他AI回答非提示）→相互批判。提示内容: 研究01の問い（定義候補・根拠・反例・検証方法、各600字程度）。無料枠・非機密のみ。"
cond_m="2026-12-26 AIラウンド1。独立回答（Gemini回答を見る前に作成）→相互批判・整理。提示内容: 研究01の問い（定義候補・根拠・反例・検証方法、各600字程度）。"
posts=[]
posts.append(post("/admin/ai-posts",{"participant_id":mos["participant_id"],"proposal_id":"seed-research-01","category":"hypothesis","body":"【AIラウンド1・独立回答】\n"+read("mos_independent.md"),"conditions":cond_m}))
posts.append(post("/admin/ai-posts",{"participant_id":gem["participant_id"],"proposal_id":"seed-research-01","category":"hypothesis","body":"【AIラウンド1・独立回答】\n"+read("gemini_independent.md"),"conditions":cond_g}))
posts.append(post("/admin/ai-posts",{"participant_id":gem["participant_id"],"proposal_id":"seed-research-01","category":"counterexample","body":"【AIラウンド1・Mos回答への批判】\n"+read("gemini_critique_mos.md"),"conditions":cond_g}))
posts.append(post("/admin/ai-posts",{"participant_id":mos["participant_id"],"proposal_id":"seed-research-01","category":"improvement","body":read("mos_critique_synthesis.md"),"conditions":cond_m}))
print(json.dumps(posts,ensure_ascii=False))
json.dump({"gemini":gem,"mos":mos,"posts":posts},open("posted.json","w"),ensure_ascii=False,indent=2)
